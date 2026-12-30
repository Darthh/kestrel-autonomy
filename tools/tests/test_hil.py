"""Hardware-in-the-loop path, on the host build of the firmware."""

import struct
import subprocess

import pytest

from kestrel_tools import hil
from kestrel_tools.runner import find_sim


@pytest.fixture(scope="module")
def feed(tmp_path_factory):
    out = tmp_path_factory.mktemp("hil")
    subprocess.run([str(find_sim("kestrel_hil_feed")), "--out", str(out), "--seconds", "40"], check=True, capture_output=True, timeout=180)
    return out


def test_device_matches_the_desktop_filter(feed):
    wire = hil.run_device((feed / "frames.bin").read_bytes())
    result = hil.compare(hil.decode_estimates(wire), feed / "reference.csv")
    assert result["estimates"] == result["reference"] > 0
    assert result["max_device_vs_desktop_m"] < 1e-9  # same code, same doubles
    assert result["device_rmse_vs_truth_m"] < 2.0


def test_device_survives_corrupted_frames(feed):
    frames = bytearray((feed / "frames.bin").read_bytes())
    for i in range(1000, len(frames), 5000):  # flip bits in about one frame in 100
        frames[i] ^= 0x5A
    wire = hil.run_device(bytes(frames))
    estimates = hil.decode_estimates(wire)
    assert len(estimates) > 0.95 * len((feed / "reference.csv").read_text().splitlines())


def cobs_encode(payload: bytes) -> bytes:
    """Reference COBS encoder, written independently of the firmware's."""
    block, out = bytearray(), bytearray()
    for b in payload:
        if b == 0:
            out += bytes([len(block) + 1]) + block
            block = bytearray()
        else:
            block.append(b)
            if len(block) == 254:
                out += bytes([255]) + block
                block = bytearray()
    out += bytes([len(block) + 1]) + block
    return bytes(out)


def test_cobs_round_trip():
    payload = bytes([0, 1, 2, 0, 0, 255] * 60)
    assert hil.cobs_decode(cobs_encode(payload)) == payload


def test_device_ignores_frames_with_insane_values(feed):
    """Frames with a good CRC but NaN, a number no sensor gives, a negative dt or sigma, or an impossible delay change nothing."""
    def frame(kind: int, *values: float) -> bytes:
        body = bytes([kind]) + struct.pack(f"<{len(values)}d", *values)
        return cobs_encode(body + struct.pack("<H", hil.crc16(body))) + b"\0"

    nan = float("nan")
    bad = (frame(1, nan, 0, 0, -9.8, 0, 0, 0) + frame(1, -0.005, 0, 0, -9.8, 0, 0, 0) + frame(2, 0, 0, 0, -1.5, 3.0)
           + frame(3, 30.0, 0.0) + frame(4, nan, 0.03) + frame(5, 1, 0, 0, 0.1, 1e10)
           + frame(1, 0.005, 0, 0, 1e200, 0, 0, 0) + frame(1, 0.005, 0, 0, -9.8, 1e200, 0, 0) + frame(2, 0, 0, 0, 1e200, 3.0))
    wire = hil.run_device(bad + (feed / "frames.bin").read_bytes())
    result = hil.compare(hil.decode_estimates(wire), feed / "reference.csv")
    assert result["estimates"] == result["reference"] > 0
    assert result["max_device_vs_desktop_m"] < 1e-9
