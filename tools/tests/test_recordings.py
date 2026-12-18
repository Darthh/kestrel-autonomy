"""No public data or network needed to exercise the measurement and scoring paths."""

import hashlib
import io
import json
import struct

import numpy as np
import pytest

from kestrel_tools import recorded_imu, recordings, runner, validation


def block(data):
    return struct.pack("<I", len(data)) + data


def fields(**kwargs):
    return b"".join(block(k.encode() + b"=" + v) for k, v in kwargs.items())


def test_prefix_decodes_sensor_stamp_not_arrival_time(tmp_path):
    conn = struct.pack("<I", 1)
    connection = block(fields(op=b"\x07", conn=conn, topic=b"/imu")) + block(fields(type=b"sensor_msgs/Imu"))
    body = (struct.pack("<4I", 8, 12, 500000000, 3) + b"imu" + bytes(104) +
            struct.pack("<3d", 1, 2, 3) + bytes(72) + struct.pack("<3d", 4, 5, 6) + bytes(72))
    data = block(fields(op=b"\x02", conn=conn, time=bytes(8))) + block(body)
    chunk = block(fields(op=b"\x05", compression=b"none")) + block(connection + data)
    path = tmp_path / "test.bag"
    path.write_bytes(b"#ROSBAG V2.0\n" + chunk + chunk[:-10])
    assert recorded_imu.read_imu(path, "/imu", prefix=True).tolist() == [[12.5, 1, 2, 3, 4, 5, 6]]
    with pytest.raises(EOFError):
        recorded_imu.read_imu(path, "/imu")
    with pytest.raises(ValueError, match="missing IMU"):
        recorded_imu.read_imu(path, "/other", prefix=True)


def test_modified_recording_is_rejected(tmp_path):
    (tmp_path / "bull.bag").write_bytes(b"not the original sequence")
    with pytest.raises(ValueError, match="SHA-256"):
        recorded_imu.acquire(tmp_path, "bull.bag", False)


def test_download_resumes_only_matching_ranges_and_verifies_the_complete_file(tmp_path, monkeypatch):
    data = b"real bytes"
    partial = tmp_path / "example.bag.part"
    partial.write_bytes(data[:5])
    monkeypatch.setitem(recorded_imu.FILES, "example.bag",
                        ("https://example.com/example.bag", len(data), hashlib.sha256(data).hexdigest()))

    def response(request, timeout):
        assert request.get_header("Range") == "bytes=5-9"
        stream = io.BytesIO(data[5:])
        stream.status = 206
        stream.headers = {"Content-Range": "bytes 5-9/10"}
        return stream

    monkeypatch.setattr(recorded_imu.urllib.request, "urlopen", response)
    path = recorded_imu.acquire(tmp_path, "example.bag", True)
    assert not partial.exists() and path.read_bytes() == data


def still():
    t = np.arange(1001) / 200
    imu = np.zeros((len(t), 7))
    imu[:, 0], imu[:, 6] = t, 9.80665
    gt = np.zeros((len(t), 11))
    gt[:, 0], gt[:, 4] = t, 1
    return imu, gt


def test_no_score_for_disjoint_clocks_or_incomplete_windows(tmp_path):
    imu, gt = still()
    gt[:, 0] += 300
    row = recordings.evaluate({}, imu, gt, None, tmp_path)
    assert row["windows"] == 0 and row["overlap"] == 0 and "endpoint_rms" not in row
    imu, gt = still()
    row = recordings.evaluate({}, np.delete(imu, np.s_[300:350], axis=0), gt, None, tmp_path)
    assert row["windows"] == 0 and row["gaps"] == 1 and "curve" not in row
    row = recordings.evaluate({}, imu, np.delete(gt, np.s_[300:390], axis=0), None, tmp_path)
    assert row["gaps"] == 1
    gt[2, 0] = gt[1, 0]
    with pytest.raises(ValueError, match="time-ordered"):
        recordings.evaluate({}, imu, gt, None, tmp_path)


def test_tum_velocity_only_uses_past_motion_and_resets_at_gaps():
    t = np.r_[np.arange(10) / 10, 2 + np.arange(10) / 10]
    poses = np.zeros((len(t), 8))
    poses[:, 0], poses[:, 1], poses[:, 4] = t, t**2, 1
    gt = recordings.velocity(poses)
    assert gt[:, 0].tolist() == pytest.approx([*t[3:10], *t[13:]])
    assert gt[:, 8] == pytest.approx(2*gt[:, 0] - .3)


def test_recorded_prediction_has_no_reference_or_seed_aiding(tmp_path):
    try:
        binary = runner.find_sim("kestrel_replay")
    except FileNotFoundError:
        pytest.skip("build kestrel_replay to exercise C++")
    imu, gt = still()
    imu[:, 4] = 1.0
    _, measured, reference = next(recordings.windows(imu, gt))
    a = recordings.replay(binary, tmp_path, measured, reference, 7)
    assert a[-1, 2] == pytest.approx(12.5)  # 0.5 * acceleration * 5^2
    assert a[-1, 3] == pytest.approx(0)
    reference[1:, 1] = 85
    reference[1:, 8] = 7
    b = recordings.replay(binary, tmp_path, measured, reference, 7)
    assert b[-1, 0] == 85
    assert np.array_equal(a[:, 2:4], b[:, 2:4])
    assert not np.array_equal(a[:, 4:6], b[:, 4:6])
    c = recordings.replay(binary, tmp_path, measured, reference, 8)
    assert np.array_equal(c[:, 2:4], b[:, 2:4])
    assert not np.array_equal(c[:, 4:6], b[:, 4:6])


def test_calibration_weights_flights_equally_and_only_reads_verified_development_data(tmp_path, monkeypatch):
    pins = {}
    for i, name in enumerate(validation.RECORDINGS):
        # The last flight is longer than all the others put together.
        folder = tmp_path / name
        folder.mkdir()
        gt = np.zeros((20 if i == 3 else 2, 17))
        gt[:, 11:] = i + np.arange(6)
        path = folder / "groundtruth.csv"
        np.savetxt(path, gt, delimiter=",")
        pins[name] = {"groundtruth.csv": recorded_imu.digest(path)}
    monkeypatch.setattr(recordings, "development_pins", lambda: pins)
    assert recordings.calibration(tmp_path) == pytest.approx(1.5 + np.arange(6))
    path.write_text("changed")
    with pytest.raises(ValueError, match="digest"):
        recordings.calibration(tmp_path)
    monkeypatch.setitem(recordings.HOLDOUT, validation.RECORDINGS[0], {})
    with pytest.raises(ValueError, match="disjoint"):
        recordings.calibration(tmp_path)


def test_paired_profiles_are_repeatable_and_cannot_change_recorded_predictions(tmp_path):
    try:
        binary = runner.find_sim("kestrel_replay")
    except FileNotFoundError:
        pytest.skip("build kestrel_replay to exercise C++")
    _, imu, ref = next(recordings.windows(*still()))
    baseline = recordings.replay(binary, tmp_path, imu, ref, 2)

    def study(offset):
        track = recordings.replay(binary, tmp_path, imu, ref, 2, offset)
        assert np.array_equal(track, baseline)
        return np.loadtxt(tmp_path / "imu-study.csv", skiprows=1, delimiter=",")

    a = study(np.zeros(6))
    b = study([0, 0, 0, 1, 0, 0])
    assert a.shape == (recordings.TRIALS, 3)
    assert np.array_equal(a, study(np.zeros(6)))
    assert np.array_equal(a[:, :2], b[:, :2])
    assert a[0, 0] == pytest.approx(np.linalg.norm(baseline[-1, 4:6]), abs=1e-8)
    assert np.all(np.std(a, axis=0) > 0)
    assert np.mean(b[:, 2]) == pytest.approx(12.5, abs=.5)


def test_disjoint_clocks_are_rejected_in_legacy_mode(tmp_path):
    import subprocess

    try:
        binary = runner.find_sim("kestrel_replay")
    except FileNotFoundError:
        pytest.skip("build kestrel_replay to exercise C++")
    imu, gt = still()
    imu[:, 0] = (imu[:, 0] + 1000) * 1e9
    gt[:, 0] *= 1e9
    np.savetxt(tmp_path / "imu.csv", imu, delimiter=",")
    np.savetxt(tmp_path / "groundtruth.csv", np.pad(gt, ((0, 0), (0, 6))), delimiter=",")
    result = subprocess.run([str(binary), str(tmp_path), "--out", str(tmp_path)], capture_output=True, text=True)
    assert result.returncode == 2 and "no replay interval" in result.stderr


def test_published_report_is_complete_and_recomputable():
    report = json.loads((recordings.RESULTS / "recordings.json").read_text(encoding="utf-8"))
    assert report["protocol"] == "imu-coast-v1"
    assert "BSD 3-Clause" in report["notice"]
    rows = {row["id"]: row for row in report["rows"]}
    assert rows.keys() == {*recordings.HOLDOUT, *validation.RECORDINGS, "runehamar", "fyllingsdalen", "bull-rock"}
    assert set(recordings.HOLDOUT).isdisjoint(validation.RECORDINGS)
    assert report["study"]["training"] == list(validation.RECORDINGS)
    assert report["study"]["trials"] == recordings.TRIALS
    assert len(report["study"]["profiles"]) == 3
    assert rows["bull-rock"]["status"] == "Unscored" and "endpoint" not in rows["bull-rock"]
    for name, row in rows.items():
        assert len(row["sha256"]) == 2
        if name in recordings.HOLDOUT:
            assert row["split"] == "Holdout" and row["sha256"] == recordings.HOLDOUT[name]
            study = np.array(row["profile_window_rms"])
            assert study.shape == (row["windows"], 3)
            assert np.isfinite(study).all() and (study >= 0).all()
            assert recordings.rms(study, axis=0) == pytest.approx(row["profile_rms"], abs=1e-5)
        else:
            assert "profile_rms" not in row
        if name not in ("runehamar", "fyllingsdalen"):
            assert "traces" not in row
        if name == "bull-rock":
            continue
        assert row["windows"] == len(row["starts"]) == len(row["endpoint"]) > 0
        assert np.all(np.diff(row["starts"]) >= report["seconds"] - 1e-6)
        assert len(row["curve"]) == len(report["time"])
        end = np.array(row["endpoint"])
        assert np.isfinite(end).all() and (end >= 0).all()
        assert recordings.rms(end, axis=0) == pytest.approx(row["endpoint_rms"], abs=1e-5)
        assert row["curve"][-1] == row["endpoint_rms"]
        assert end.max(axis=0).tolist() == row["endpoint_max"]
    for name in ("runehamar", "fyllingsdalen"):
        traces = np.array(rows[name]["traces"])
        error = np.linalg.norm(traces[:, :, 2:4] - traces[:, :, :2], axis=2)
        assert recordings.rms(error, axis=0) == pytest.approx(np.array(rows[name]["curve"])[:, 0], abs=.0002)
