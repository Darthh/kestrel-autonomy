"""Fetch the IMU and ground-truth CSVs of one EuRoC MAV sequence without downloading it all.

    python -m kestrel_tools.euroc V1_02_medium --out data/euroc

The EuRoC data (Burri et al., IJRR 2016) is hosted on the ETH Research Collection as one
ZIP per room (6 GB for Vicon Room 1), each holding one inner ZIP per sequence. This reads
the outer ZIP's index with HTTP range requests, then streams the inner sequence ZIP and
keeps only mav0/imu0/data.csv and mav0/state_groundtruth_estimate0/data.csv, discarding the
camera images as they pass. The data is "In Copyright - Non-Commercial Use Permitted", so it
is fetched on demand and never committed.
"""

from __future__ import annotations

import argparse
import io
import struct
import sys
import time
import urllib.request
import zipfile
import zlib
from pathlib import Path

API = "https://www.research-collection.ethz.ch/server/api/core/bitstreams/{}/content"
ROOMS = {  # bitstream ids of the per-room ZIPs, from doi:10.3929/ethz-b-000690084
    "V1": ("02ecda9a-298f-498b-970c-b7c44334d880", "vicon_room1"),
    "V2": ("ea12bc01-3677-4b4c-853d-87c7870b8c44", "vicon_room2"),
    "MH": ("7b2419c1-62b5-4714-b7f8-485e5fe3e5fe", "machine_hall"),
}
WANTED = {"mav0/imu0/data.csv": "imu.csv", "mav0/state_groundtruth_estimate0/data.csv": "groundtruth.csv"}
HEADERS = {"User-Agent": "kestrel-euroc-fetch"}


class HttpRangeFile(io.RawIOBase):
    """A read-only, seekable remote file: every read is an HTTP Range request."""

    def __init__(self, url: str):
        with urllib.request.urlopen(urllib.request.Request(url, headers={**HEADERS, "Range": "bytes=0-0"}), timeout=60) as r:
            if r.status != 206:
                raise RuntimeError(f"server does not support range requests (HTTP {r.status})")
            self.url = r.geturl()
            self.size = int(r.headers["Content-Range"].split("/")[-1])
        self.pos = 0
        self.transferred = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = {0: offset, 1: self.pos + offset, 2: self.size + offset}[whence]
        return self.pos

    def readinto(self, buffer) -> int:
        n = min(len(buffer), self.size - self.pos)
        if n <= 0:
            return 0
        request = urllib.request.Request(self.url, headers={**HEADERS, "Range": f"bytes={self.pos}-{self.pos + n - 1}"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=120) as r:
                    data = r.read()
                break
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
        buffer[: len(data)] = data
        self.pos += len(data)
        self.transferred += len(data)
        return len(data)


class _Pushback:
    """A forward-only stream that can take back bytes it read too far."""

    def __init__(self, stream):
        self.stream = stream
        self.buffer = b""

    def read(self, n: int) -> bytes:
        if self.buffer:
            out, self.buffer = self.buffer[:n], self.buffer[n:]
            return out if len(out) == n else out + self.stream.read(n - len(out))
        return self.stream.read(n)

    def unread(self, data: bytes) -> None:
        self.buffer = data + self.buffer


def _read_exact(stream, n: int) -> bytes:
    chunks, remaining = [], n
    while remaining:
        chunk = stream.read(min(remaining, 1 << 20))
        if not chunk:
            raise EOFError("inner ZIP ended early")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _inflate_until_end(stream: _Pushback, keep: bool) -> bytes:
    """Decompress one raw-deflate member, stopping exactly at its end marker."""
    inflater = zlib.decompressobj(-15)
    out = []
    while not inflater.eof:
        chunk = stream.read(1 << 16)
        if not chunk:
            raise EOFError("inner ZIP ended inside a member")
        data = inflater.decompress(chunk)
        if keep:
            out.append(data)
    stream.unread(inflater.unused_data)
    return b"".join(out)


def stream_members(raw, wanted: set[str]):
    """Yield (name, bytes) for wanted members of a ZIP read strictly front to back.

    Walks local file headers, so it works on a non-seekable stream. Members whose sizes come
    after the data (a "data descriptor", as in EuRoC's archives) are found by inflating up to
    the end of their deflate stream, which marks its own end.
    """
    stream = _Pushback(raw)
    remaining = set(wanted)
    while remaining:
        header = stream.read(30)
        if len(header) < 30 or header[:4] != b"PK\x03\x04":
            break  # central directory reached
        _, _, flags, method, _, _, _, comp_size, _, name_len, extra_len = struct.unpack("<IHHHHHIIIHH", header)
        name = _read_exact(stream, name_len).decode("utf-8", "replace")
        _read_exact(stream, extra_len)
        key = next((w for w in remaining if name.endswith(w)), None)
        if flags & 0x08:
            if method == 8:
                data = _inflate_until_end(stream, keep=key is not None)
            elif name.endswith("/"):
                data = b""  # directory: no data
            else:
                raise RuntimeError(f"{name}: stored member with a data descriptor cannot be streamed")
            descriptor = stream.read(4)
            _read_exact(stream, 12 if descriptor == b"PK\x07\x08" else 8)  # crc + sizes (+ signature)
        else:
            data = _read_exact(stream, comp_size)
            if method == 8:
                data = zlib.decompress(data, -15)
        if key is not None:
            yield key, data
            remaining.discard(key)


def fetch(sequence: str, out_dir: Path) -> Path:
    room_key = sequence[:2]
    if room_key not in ROOMS:
        raise SystemExit(f"unknown sequence {sequence!r}: expected V1_..., V2_... or MH_...")
    bitstream, folder = ROOMS[room_key]
    target = out_dir / sequence
    if all((target / name).exists() for name in WANTED.values()):
        print(f"{sequence}: already in {target}")
        return target
    remote = HttpRangeFile(API.format(bitstream))
    outer = zipfile.ZipFile(io.BufferedReader(remote, buffer_size=1 << 20))
    inner_name = f"{folder}/{sequence}/{sequence}.zip"
    info = outer.getinfo(inner_name)
    print(f"{sequence}: streaming {inner_name} ({info.compress_size / 1e6:.0f} MB) from a {remote.size / 1e9:.1f} GB archive")
    target.mkdir(parents=True, exist_ok=True)
    start = time.time()
    with outer.open(info) as inner:
        for key, data in stream_members(inner, set(WANTED)):
            (target / WANTED[key]).write_bytes(data)
            print(f"  kept {key} ({len(data) / 1e6:.1f} MB) after {remote.transferred / 1e6:.0f} MB transferred")
    print(f"  done in {time.time() - start:.0f} s, {remote.transferred / 1e6:.0f} MB transferred")
    missing = [n for n in WANTED.values() if not (target / n).exists()]
    if missing:
        raise SystemExit(f"{sequence}: did not find {missing} in the archive")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch EuRoC IMU and ground truth for one sequence.")
    parser.add_argument("sequence", help="e.g. V1_02_medium")
    parser.add_argument("--out", type=Path, default=Path("data/euroc"))
    args = parser.parse_args(argv)
    fetch(args.sequence, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
