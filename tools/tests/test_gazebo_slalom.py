"""Exercise the course and scoring without installing Gazebo in the test runner."""

import json
import subprocess

import numpy as np
import pytest

from gazebo import slalom
from kestrel_tools import runner


def test_force_schedule_reaches_every_gate_and_landing_site():
    gates, _, speed = slalom.course()
    velocity = np.cumsum(list(slalom.accelerations()), axis=0) * slalom.DT
    assert np.linalg.norm(velocity, axis=1).max() <= speed + 1e-8
    assert np.linalg.norm(velocity[-1]) < 1e-8
    positions = np.cumsum(velocity, axis=0) * slalom.DT
    assert positions[-1] == pytest.approx([*gates[-1][:2], 0], abs=.001)
    for gate in gates:
        assert np.linalg.norm(positions - gate, axis=1).min() < .001


def test_first_crossing_interpolates_and_rejects_missing_gates_or_time_gaps(tmp_path):
    track = [(0, 0, 0, 9), (.1, 2, 4, 11), (.2, 0, 3, 8), (.3, 1, 0, 6)]
    assert slalom.crossing(track, 1) == pytest.approx((2., 10.))
    with pytest.raises(ValueError, match="missing forward"):
        slalom.crossing(track, 3)
    csv = tmp_path / "bad.csv"
    csv.write_text("t,px,py,pz\n0,0,0,0\n1,1,0,-1\n")
    with pytest.raises(ValueError, match="gaps"):
        slalom.read_track(csv)


@pytest.mark.parametrize("profile", ["default", "rotors"])
def test_kestrel_slalom_with_gps_loss(tmp_path, profile):
    try:
        binary = runner.find_sim()
    except FileNotFoundError:
        pytest.skip("build kestrel_sim to exercise the native simulator")
    subprocess.run([str(binary), str(slalom.CONFIG), "--seed", "1", "--out", str(tmp_path),
                    "--set", "imu_profile=" + profile], check=True, timeout=60)
    assert "gps_lost" in (tmp_path / "events.csv").read_text(encoding="utf-8")
    gates, height, _ = slalom.course()
    # Straight lines through the same gate centres as the ideal Gazebo path.
    reference = [(0, 0, 0, height), *((i, *gate) for i, gate in enumerate(gates, 1))]
    scores = slalom.compare(reference, tmp_path)
    assert scores["outcome"] == "completed"
    assert len(scores["gate_errors_m"]) == 6
    assert scores["gate_rms_m"] < 3
    summary_path = tmp_path / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["waypoints"][0][0] += 1
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(ValueError, match="different course"):
        slalom.compare(reference, tmp_path)
