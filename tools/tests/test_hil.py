"""Hardware-in-the-loop path, on the host build of the firmware."""

import subprocess

import pytest

from kestrel_tools import hil
from kestrel_tools.runner import find_sim


@pytest.fixture(scope="module")
def feed(tmp_path_factory):
    out = tmp_path_factory.mktemp("hil")
    subprocess.run([str(find_sim("kestrel_hil_feed")), "--out", str(out), "--seconds", "40"], check=True, capture_output=True)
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


def test_cobs_round_trip():
    payload = bytes([0, 1, 2, 0, 0, 255] * 60)
    encoded = bytearray()
    # Reference COBS encoder, written independently of the firmware's.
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
    encoded = bytes(out)
    assert hil.cobs_decode(encoded) == payload
