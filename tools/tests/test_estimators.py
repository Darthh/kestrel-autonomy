"""The scoreboard of other navigation programs: paths are laid and scored as docs/SCOREBOARD.md says, and it shows what was scored."""
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT / "benchmarks/estimators.py").is_file():
    pytest.skip("needs the source tree", allow_module_level=True)
sys.path.insert(0, str(ROOT / "benchmarks"))
import estimators  # noqa: E402


def turn(x, y, z):
    """Rotation by a vector, rad."""
    v = np.array([x, y, z], float)
    angle = np.linalg.norm(v)
    if angle == 0:
        return np.eye(3)
    a, b, c = v / angle
    K = np.array([[0, -c, b], [c, 0, -a], [-b, a, 0]])
    return np.eye(3) + math.sin(angle) * K + (1 - math.cos(angle)) * K @ K


def rows(times, places, turns):
    return np.array([[t, *p, *estimators.quaternion(R)] for t, p, R in zip(times, places, turns)])


def test_quaternions_go_both_ways():
    for v in ((0, 0, 0), (0.3, -1.2, 2.0), (math.pi, 0, 0), (0, 0, 3.1)):
        R = turn(*v)
        assert np.allclose(estimators.rotation(estimators.quaternion(R)), R)


def test_a_path_in_a_frame_of_its_own_is_laid_on_the_true_one():
    times = np.arange(0, 10.01, 0.05)
    places = np.column_stack([5 * times, 3 * np.sin(times), -5 - 0.1 * times])
    turns = [turn(0.1 * math.sin(t), 0.05, 0.4 * t) for t in times]
    truth = rows(times, places, turns)
    start = 40  # 2 s
    # A program without an IMU calls its first pose the origin.
    R0 = turns[start]
    own = rows(times[start:], [R0.T @ (p - places[start]) for p in places[start:]], [R0.T @ R for R in turns[start:]])
    assert np.allclose(estimators.laid(own, truth, False, 2.0)[:, 1:], places[start:], atol=1e-6)
    # One with an IMU knows the vertical, and nothing of north. A tilt that it gets wrong stays its own mistake.
    Q = turn(0, 0, 1.3)
    level = rows(times[start:], [Q @ p + 7 for p in places[start:]], [Q @ R for R in turns[start:]])
    assert np.allclose(estimators.laid(level, truth, True, 2.0)[:, 1:], places[start:], atol=1e-6)
    tilted = rows(times[start:], [turn(0, 0.1, 0) @ p for p in places[start:]], [turn(0, 0.1, 0) @ R for R in turns[start:]])
    assert np.linalg.norm(estimators.laid(tilted, truth, True, 2.0)[-1, 1:] - places[-1]) > 2
    # Kestrel is given its place too, and keeps the north of its own compass.
    off = np.column_stack([times, places + [2, -1, 0.5]])
    assert np.allclose(estimators.placed(off, truth, 2.0)[:, 1:], places[start:])
    # What came before `start` is not scored.
    assert estimators.laid(truth, truth, True, 3.0)[0, 0] == pytest.approx(3.0)
    assert len(estimators.laid(truth, truth, True, 30.0)) == 0


def test_scores_by_hand():
    true = [[t, 4.0 * t, 0.0, -5.0] for t in range(1, 11)]
    path = [[t, 4.0 * t, 3.0, -1.0] for t in range(1, 6)]  # 5 m off, and lost half way
    got = estimators.score({"true": true, "paths": {"x": path, "y": []}}, "x")
    assert got == {"tracked": 0.5, "length_m": 36.0, "rms_m": 5.0, "worst_m": 5.0, "end_m": 5.0}
    lost = {"length_m": 36.0, "rms_m": math.inf, "worst_m": math.inf, "end_m": math.inf}
    assert estimators.score({"true": true, "paths": {"y": []}}, "y") == {"tracked": 0.0, **lost}
    assert estimators.score({"true": true, "paths": {"x": path[:4]}}, "x") == {"tracked": 0.4, **lost}  # right, but only for a while


def test_a_flight_without_a_result_counts_as_lost():
    true = [[t, 4.0 * t, 0.0, -5.0] for t in range(1, 11)]
    near, far = ([[t, 4.0 * t, off, -5.0] for t in range(1, 11)] for off in (1.0, 2.0))
    paths = [{"kestrel": far, "kiss_icp": near, "genz_icp": near}] + [{"kestrel": far, "genz_icp": near}] * 2 + [{"kestrel": far, "kiss_icp": []}] * 2
    table = estimators.tables([{"flight": "lidar_hall", "true": true, "paths": p} for p in paths])["lidar_hall"].splitlines()
    assert [line.split(" | ")[2:] for line in table[2:5]] == [["1.00", "–", "1.00", "60 % |"], ["2.00", "2.00", "2.00", "100 % |"], ["–", "–", "–", "20 % |"]]
    assert "GenZ" in table[2] and "KISS" in table[4] and len(table) == 7  # and no row for a program that did not run


def test_a_pose_is_stamped_with_the_moment_it_is_for(monkeypatch):
    class Odometry:
        last_pose = np.eye(4)

        def register_frame(self, points, times):
            assert times.min() == 0 and times.max() == 1

    turn = (400_000_000, np.zeros((3, 3)), np.array([200_000_000, 300_000_000, 400_000_000]))
    monkeypatch.setattr(estimators, "turns", lambda recording: [turn])
    for at, seconds in ((1.0, 0.4), (0.5, 0.3)):
        (t, _), = estimators.scan_matcher(Odometry(), None, at)
        assert t == pytest.approx(seconds)


def test_seconds_in_which_a_program_was_lost_are_not_made_up():
    path = np.array([[t, t, 0, 0] for t in (1.0, 1.5, 2.0, 2.5, 6.4, 6.9, 7.4)])
    assert [row[0] for row in estimators.once_a_second(path, 0.0)] == [1.0, 2.0, 7.0]


def test_a_recording_is_read_as_it_was_written(tmp_path):
    folder = tmp_path / "sensors/mav0/lidar0"
    (folder / "data").mkdir(parents=True)
    head = b"# .PCD v0.7\nPOINTS 2\nDATA binary\n"
    (folder / "data/200000000.pcd").write_bytes(head + b"".join(struct.pack("<ffffH", 1, 2, 3, 0.0, 4) for _ in range(2)))
    (folder / "data/400000000.pcd").write_bytes(head + struct.pack("<ffffH", 1, 2, 3, -0.2, 0) + struct.pack("<ffffH", 4, 5, 6, 0.0, 1))
    (folder / "data.csv").write_text("#timestamp [ns],filename\n200000000,200000000.pcd\n400000000,400000000.pcd\n")
    (ns, points, times), = estimators.turns(tmp_path)  # the first was made in an instant
    assert ns == 400000000 and np.array_equal(points, [[1, -2, -3], [4, -5, -6]])  # forward, left, up
    assert np.abs(times - [200000000, 400000000]).max() < 10


@pytest.mark.skipif(not estimators.RESULTS.is_file(), reason="nothing published")
def test_the_page_shows_what_was_scored():
    results = json.loads(estimators.RESULTS.read_text(encoding="utf-8"))["flights"]
    assert {entry["flight"] for entry in results} == set(estimators.FLIGHTS)
    assert estimators.write_page(estimators.PAGE, estimators.tables(results)) == estimators.PAGE.read_text(encoding="utf-8")
