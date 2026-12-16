"""EuRoC tooling: the streaming ZIP reader offline, and the real-data replay when the data is present."""

import io
import zipfile

import pytest

from kestrel_tools import euroc, runner


class _OneWay(io.RawIOBase):
    """A write-only, non-seekable sink, so zipfile writes data descriptors as EuRoC's archives have."""

    def __init__(self):
        self.data = bytearray()

    def writable(self):
        return True

    def write(self, b):
        self.data += b
        return len(b)


def test_stream_members_reads_data_descriptor_members_in_order():
    sink = _OneWay()
    with zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("mav0/cam0/data.csv", b"skip me\n" * 5000)
        z.writestr("mav0/imu0/data.csv", b"#t,wx\n1,0.5\n" * 300)
        z.writestr("mav0/state_groundtruth_estimate0/data.csv", b"#t,px\n1,2\n" * 300)
    raw = bytes(sink.data)
    assert raw[6] & 0x08, "the test archive should use data descriptors"
    got = dict(euroc.stream_members(io.BytesIO(raw), set(euroc.WANTED)))
    assert got["mav0/imu0/data.csv"] == b"#t,wx\n1,0.5\n" * 300
    assert got["mav0/state_groundtruth_estimate0/data.csv"] == b"#t,px\n1,2\n" * 300


SEQUENCE = runner.ROOT / "data" / "euroc" / "V1_02_medium"


@pytest.mark.skipif(not (SEQUENCE / "imu.csv").exists(), reason="EuRoC data not fetched (python -m kestrel_tools.euroc V1_02_medium)")
def test_replay_on_real_imu_is_accurate_and_consistent(tmp_path):
    rows = {(r["imu_noise_scale"], r["mode"], r["velocity"]): r for r in euroc.evaluate(SEQUENCE, tmp_path, seeds=5)}
    tuned = rows[(8.0, "aided", "synthetic")]
    assert tuned["rmse_h"] < 0.1 and 2.0 < tuned["anees"] < 4.5
    assert rows[(8.0, "denied", "synthetic")]["rmse_h"] < 0.3
    assert rows[(1.0, "inertial", "synthetic")]["anees"] > rows[(8.0, "inertial", "synthetic")]["anees"]  # datasheet noise is overconfident
    stereo = rows.get((8.0, "denied", "stereo VO"))
    if stereo is not None:  # real stereo VO, once the cameras have been fetched and processed
        assert stereo["rmse_h"] < 0.4 and stereo["max_h"] < 1.0 and stereo["anees"] < 4.5


SECOND = runner.ROOT / "data" / "euroc" / "V1_01_easy"


@pytest.mark.skipif(not (SECOND / "imu.csv").exists(), reason="EuRoC V1_01_easy not fetched")
def test_second_sequence_stays_accurate_though_8x_is_not_enough_to_be_consistent(tmp_path):
    rows = {(r["imu_noise_scale"], r["mode"]): r for r in euroc.evaluate(SECOND, tmp_path, seeds=3)}
    assert rows[(8.0, "aided")]["rmse_h"] < 0.1 and rows[(8.0, "denied")]["rmse_h"] < 0.6
    assert rows[(8.0, "aided")]["anees"] < rows[(1.0, "aided")]["anees"]  # inflation helps, as on V1_02
    assert rows[(8.0, "inertial")]["anees"] < 4.5


def test_member_path_refuses_names_that_leave_the_target(tmp_path):
    assert euroc.member_path(tmp_path, "mav0/cam0/data/1.png") == (tmp_path / "cam0" / "data" / "1.png").resolve()
    with pytest.raises(ValueError, match="outside"):
        euroc.member_path(tmp_path, "mav0/cam0/../../../../evil.txt")
