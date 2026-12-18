"""Pinned sensor inputs for offline replay. No ROS installation or dataset in the checkout required."""

from __future__ import annotations

import hashlib
import io
import struct
import urllib.request
from pathlib import Path

import numpy as np

NTNU = "https://huggingface.co/datasets/ntnu-arl/unified_autonomy_stack_datasets"
REVISION = f"{NTNU}/resolve/4d661397ae1936f34cf4dc50162118d863621b9a/"
TUNNEL = REVISION + "runehamar_tunnel/hornbill/"
CTU = "https://github.com/ctu-mrs/slam_datasets/tree/master/bull_rock_cave"
CAVE = "https://raw.githubusercontent.com/ctu-mrs/slam_datasets/cfa7bfd367791e1bc63cf74da1a44afeb2f2b55c/bull_rock_cave/0_front/"
# Only the first GiB of the 23.66 GB cave bag. The digest is for the prefix alone.
FILES = {
    "runehamar.bag": (TUNNEL + "sensors_only.bag", 4533228712,
                      "5d608e35eb0ed8f5aad1403d6433e51f17516f3c81f1f35a4901097a5c6e0665"),
    "runehamar.tum": (TUNNEL + "gt_odometry.tum", 885261,
                      "7ac1be2323c886b180594888b0fbdc9550522aebd0f5e483f9fec7d8c3cfeae2"),
    "fyllingsdalen.bag": (REVISION + "fyllingsdalen_tunnel/sensors_only.bag", 6143800041,
                          "19c4fe040f28ddf19b8ecf0734ab7b8c1914d54f130a21f9f00a2d899c98bb19"),
    "fyllingsdalen.tum": (REVISION + "fyllingsdalen_tunnel/gt_odometry.tum", 890231,
                          "e763f75f939a092c58b91d79d1875c3aba694958c49383372e7f5e0a1bc0b9bd"),
    "bull.bag": ("https://nasmrs.fel.cvut.cz/index.php/s/2MkQCtAFbxiv8G8/download", 1 << 30,
                 "ffc04701124ecc6b90139ace0fd30d78128e9c38927f3f7970e6644ef27a89be"),
    "trajectory_groundtruth.txt": (CAVE + "trajectory_groundtruth.txt", 49603,
                                   "443a9b2360d2aa435eb33e831ef6623e63ce6c46620db6edafdca357d178e768"),
}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def acquire(folder: Path, name: str, fetch: bool) -> Path:
    """Resume a large download at the last verified byte range. Never unpack or run remote code."""
    url, size, expected = FILES[name]
    path = folder / name
    if not path.exists() and fetch:
        folder.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(path.suffix + ".part")
        with partial.open("ab") as out:
            while out.tell() < size:
                start = out.tell()
                end = min(start + (64 << 20), size) - 1
                req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})
                with urllib.request.urlopen(req, timeout=150) as response:
                    whole = start == 0 and end == size - 1 and response.status == 200
                    if not whole and (response.status != 206 or not response.headers.get("Content-Range", "").startswith(
                            f"bytes {start}-{end}/")):
                        raise ValueError(f"{name}: expected HTTP range {start}-{end}")
                    block = response.read(end - start + 2)
                    if len(block) != end - start + 1:
                        raise ValueError(f"{name}: incomplete or oversized range")
                    out.write(block)
                print(f"{name} {out.tell():,}/{size:,} bytes", flush=True)
        if digest(partial) != expected:
            raise ValueError(f"{partial}: SHA-256 mismatch, discard the partial file before retrying")
        partial.rename(path)
    elif not path.exists():
        raise FileNotFoundError(f"{path} missing, see --fetch")
    elif path.stat().st_size != size or digest(path) != expected:
        raise ValueError(f"{name}: size or SHA-256 mismatch")
    return path


def _block(f, limit: int) -> bytes:
    header = f.read(4)
    if len(header) != 4:
        raise EOFError("incomplete ROS record length")
    n, = struct.unpack("<I", header)
    if n > limit:
        raise ValueError("oversized ROS record")
    data = f.read(n)
    if len(data) != n:
        raise EOFError("incomplete ROS record")
    return data


def _fields(data: bytes) -> dict[bytes, bytes]:
    stream = io.BytesIO(data)
    fields = {}
    while stream.tell() < len(data):
        key, value = _block(stream, len(data)).split(b"=", 1)
        fields[key] = value
    return fields


def _imu(data: bytes):
    # ROS1 sensor_msgs/Imu: Header, orientation + covariance, angular velocity +
    # covariance, linear acceleration + covariance. Use the sensor stamp, never bag arrival.
    _, sec, ns, length = struct.unpack_from("<4I", data)
    offset = 16 + length
    if len(data) != offset + 296 or ns >= 10**9:
        raise ValueError("invalid sensor_msgs/Imu")
    return (sec + ns * 1e-9, *struct.unpack_from("<3d", data, offset + 104),
            *struct.unpack_from("<3d", data, offset + 200))


def read_imu(path: Path, topic: str, *, prefix=False) -> np.ndarray:
    """Read only standard IMU messages from uncompressed ROS1 v2 chunks, including prefix captures."""
    connections = set()
    samples = []
    with path.open("rb") as bag:
        if bag.read(13) != b"#ROSBAG V2.0\n":
            raise ValueError("expected a ROS1 v2 bag")
        length = path.stat().st_size
        while bag.tell() < length:
            try:
                header = _fields(_block(bag, 1 << 20))
                content = _block(bag, 32 << 20)
            except EOFError:
                if prefix:
                    break  # last partial chunk of the pinned prefix is excluded
                raise
            if header[b"op"] != b"\x05":
                continue
            if header[b"compression"] != b"none":
                raise ValueError("only uncompressed ROS chunks are supported")
            stream = io.BytesIO(content)
            while stream.tell() < len(content):
                record = _fields(_block(stream, 1 << 20))
                payload = _block(stream, len(content))
                conn = record[b"conn"]
                if record[b"op"] == b"\x07" and record[b"topic"] == topic.encode():
                    if _fields(payload)[b"type"] != b"sensor_msgs/Imu":
                        raise ValueError("unexpected ROS topic type")
                    connections.add(conn)
                elif record[b"op"] == b"\x02" and conn in connections:
                    samples.append(_imu(payload))
    if not samples:
        raise ValueError(f"missing IMU samples on {topic}")
    return np.array(samples)
