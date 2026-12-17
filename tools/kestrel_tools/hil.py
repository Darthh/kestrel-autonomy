"""Hardware-in-the-loop: stream a sensor feed to a device and check it against the desktop.

    python -m kestrel_tools.hil --feed runs/hil                      # host build of the firmware
    python -m kestrel_tools.hil --feed runs/hil --port COM5          # a real board (needs pyserial)

The feed comes from `kestrel_hil_feed` (frames.bin + reference.csv). The device runs the
same filter code, so its estimates should match the desktop reference to rounding error.
"""

from __future__ import annotations

import argparse
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

from .runner import find_sim

ESTIMATE = 16


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def cobs_decode(data: bytes) -> bytes | None:
    out, i = bytearray(), 0
    while i < len(data):
        code = data[i]
        if code == 0 or i + code > len(data):
            return None
        out += data[i + 1 : i + code]
        i += code
        if code != 0xFF and i < len(data):
            out.append(0)
    return bytes(out)


def decode_estimates(wire: bytes) -> np.ndarray:
    """Estimate frames (t, n, e, d, vn, ve, vd, qw, qx, qy, qz, pnn, pee, pdd) as rows."""
    rows = []
    for chunk in wire.split(b"\x00"):
        frame = cobs_decode(chunk) if chunk else None
        if not frame or len(frame) < 3 or crc16(frame[:-2]) != frame[-2] | (frame[-1] << 8):
            continue
        if frame[0] == ESTIMATE and (len(frame) - 3) == 14 * 8:
            rows.append(struct.unpack("<14d", frame[1:-2]))
    return np.array(rows)


def run_device(frames: bytes, port: str | None = None, baud: int = 921600) -> bytes:
    if port is None:
        proc = subprocess.run([str(find_sim("kestrel_firmware_host"))], input=frames, capture_output=True, check=True, timeout=180)
        return proc.stdout
    import serial  # pyserial, only needed for a real board

    with serial.Serial(port, baud, timeout=2) as link:
        out = bytearray()
        for i in range(0, len(frames), 512):
            link.write(frames[i : i + 512])
            out += link.read(link.in_waiting)
        out += link.read(1 << 20)
        return bytes(out)


def compare(estimates: np.ndarray, reference_csv: Path) -> dict:
    ref = np.genfromtxt(reference_csv, delimiter=",", names=True)
    n = min(len(estimates), len(ref))
    ref_pos = np.stack([ref["n"], ref["e"], ref["d"]], axis=1)[:n]
    truth = np.stack([ref["tn"], ref["te"], ref["td"]], axis=1)[:n]
    dev_pos = estimates[:n, 1:4]
    return {
        "estimates": len(estimates),
        "reference": len(ref),
        "max_device_vs_desktop_m": float(np.max(np.abs(dev_pos - ref_pos))) if n else float("nan"),
        "device_rmse_vs_truth_m": float(np.sqrt(np.mean(np.sum((dev_pos - truth) ** 2, axis=1)))) if n else float("nan"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a device against the desktop filter on the same sensor feed.")
    parser.add_argument("--feed", type=Path, required=True, help="folder written by kestrel_hil_feed")
    parser.add_argument("--port", help="serial port of a real board; default: run the host build")
    parser.add_argument("--baud", type=int, default=921600)
    args = parser.parse_args(argv)
    wire = run_device((args.feed / "frames.bin").read_bytes(), args.port, args.baud)
    result = compare(decode_estimates(wire), args.feed / "reference.csv")
    for key, value in result.items():
        print(f"{key:28s} {value}")
    return 0 if result["estimates"] == result["reference"] and result["max_device_vs_desktop_m"] < 1e-6 else 1


if __name__ == "__main__":
    sys.exit(main())
