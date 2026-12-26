"""Fitting an aircraft from its flight log: known answers come back, and what a flight cannot show is left out."""
import hashlib
import json
import subprocess

import numpy as np
import pytest

from kestrel_tools import fitlog, runner


def flight(seconds=120, tau=0.09, lift=2.4, drag=0.22, wind=(3.0, -1.5), moving=True, seed=1):
    """A made-up log: legs flown back and forth and turning, with climbs, vibration and an accelerometer offset."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, seconds, 1 / fitlog.RATE)
    n = len(t)
    speed = 6.0 if moving else 0.0
    velocity = np.column_stack([speed * np.sin(2 * np.pi * t / 21), 0.7 * speed * np.sin(2 * np.pi * t / 13), 0 * t])
    yaw = 2 * np.pi * t / 60
    zero, one = np.zeros(n), np.ones(n)
    axes = np.stack([np.stack([np.cos(yaw), -np.sin(yaw), zero], -1), np.stack([np.sin(yaw), np.cos(yaw), zero], -1), np.stack([zero, zero, one], -1)], 1)
    command = 1 / lift + (0.05 * np.sign(np.sin(2 * np.pi * t / 3.1)) if moving else 0)
    air = np.einsum("nji,nj->ni", axes, velocity - [*wind, 0.0])
    up = lift * fitlog.GRAVITY * fitlog.lagged(np.broadcast_to(command, n), tau)
    force = np.column_stack([-drag * air[:, 0] + 0.05, -drag * air[:, 1] - 0.08, -up]) + rng.normal(0, 1.0, (n, 3))
    return {"t": t, "command": np.broadcast_to(command, n).copy(), "force": force, "velocity": velocity, "axes": axes, "air": np.ones(n, bool)}


def halves(f):
    first = np.arange(len(f["t"])) < 0.6 * len(f["t"])
    return first, ~first


def test_known_thrust_motor_lag_drag_and_wind_come_back():
    f = flight()
    lift = fitlog.fit_lift(f, *halves(f))
    assert lift["thrust_to_weight"] == pytest.approx(2.4, rel=0.01)
    assert lift["motor_tau"] == pytest.approx(0.09, abs=0.015) and lift["error"] < lift["generic_error"]
    drag = fitlog.fit_drag(f, *halves(f))
    assert drag["drag_k"] == pytest.approx(0.22, rel=0.1) and drag["wind_mps"] == pytest.approx(np.hypot(3, 1.5), rel=0.15)
    assert drag["error"] < drag["generic_error"]


def test_a_hover_does_not_pretend_to_show_drag_or_lag():
    f = flight(moving=False)
    assert fitlog.fit_lift(f, *halves(f)) is None and fitlog.fit_drag(f, *halves(f)) is None
    assert fitlog.fit_power(f) is None


def test_hover_power_and_pack_energy():
    f = flight(moving=False)
    hours = f["t"] / 3600
    f["power"] = 150 + np.random.default_rng(2).normal(0, 5, len(hours))
    f["used_wh"], f["left"] = 150 * hours, 0.9 - 150 * hours / 50
    found = fitlog.fit_power(f)
    assert found["hover_w"] == pytest.approx(150, rel=0.01) and found["battery_wh"] == pytest.approx(50, rel=0.01)


def test_validation_cannot_change_fitted_lift_or_drag():
    f = flight()
    early, late = halves(f)
    lift, drag = fitlog.fit_lift(f, early, late), fitlog.fit_drag(f, early, late)
    f["force"][late] += 20.
    for before, after, keys in [
        (lift, fitlog.fit_lift(f, early, late), ("motor_tau", "gain", "thrust_to_weight")),
        (drag, fitlog.fit_drag(f, early, late), ("drag_k", "wind_mps")),
    ]:
        assert all(after[k] == before[k] for k in keys)
        assert after["error"] > before["error"]


def test_raw_resampling_never_pulls_later_measurements_into_a_fit(monkeypatch):
    stamps = np.arange(0, 40_000_001, 5_000)
    imu = np.zeros(len(stamps), dtype=[("timestamp", "u8"), ("accelerometer_m_s2", "f8", 3)])
    imu["timestamp"] = stamps
    zero, one = np.zeros(len(stamps)), np.ones(len(stamps))
    later = stamps > 24_000_000
    topics = {
        "sensor_combined": imu,
        "vehicle_local_position": dict(timestamp=stamps, z=-2. * (stamps >= 100_000), vx=zero, vy=zero, vz=zero),
        "vehicle_thrust_setpoint": dict(timestamp=stamps, xyz=np.column_stack([zero, zero, -one])),
        "vehicle_attitude": dict(timestamp=stamps, q=np.column_stack([one, zero, zero, zero])),
        "battery_status": dict(timestamp=stamps + 500, voltage_v=12. * one, current_a=one.copy(), remaining=one.copy()),
    }
    monkeypatch.setattr(fitlog, "read_ulog", lambda _: topics)
    before = fitlog.load("test.ulg")
    imu["accelerometer_m_s2"][later] += 100
    topics["battery_status"]["current_a"][stamps >= 24_000_000] += 100
    topics["vehicle_local_position"]["z"][later] = 10.
    after = fitlog.load("test.ulg")
    early = before["t"] <= 24.
    for key in ("force", "power", "used_wh", "air"):
        np.testing.assert_array_equal(before[key][early], after[key][early])


def test_only_training_power_and_charge_count(monkeypatch, tmp_path):
    path = tmp_path / "hover.ulg"
    path.touch()
    f = flight(moving=False)
    f["power"] = np.full_like(f["t"], 150.)
    f["used_wh"] = f["t"] * 150 / 3600
    f["left"] = .9 - f["used_wh"] / 50
    monkeypatch.setattr(fitlog, "load", lambda path: f)
    before = fitlog.fit(path)
    early, late = halves(f)
    f["power"][late] *= 2
    f["left"][late] -= .1
    f["used_wh"][late] += 10
    assert fitlog.fit(path)["keys"] == before["keys"] == {"battery_wh": 50., "hover_w": 150., "efficiency": 1}
    f["left"][early] = .9
    assert "battery" in fitlog.fit(path)["left_out"]
    assert "validation" in fitlog.profile(before, "test").lower()


def test_independent_recording_only_scores_the_frozen_profile(monkeypatch, tmp_path):
    path, other = tmp_path / "train.ulg", tmp_path / "second.ulg"
    path.write_bytes(b"training")
    other.write_bytes(b"training")
    train, test = flight(), flight(seed=23, wind=(0, 0))
    monkeypatch.setattr(fitlog, "load", lambda p: train if p == path else test)
    with pytest.raises(ValueError, match="independent"):
        fitlog.fit(path, holdout=other)
    before = fitlog.fit(path)
    other.write_bytes(b"test")
    first = fitlog.fit(path, holdout=other)
    test["force"] += 10
    other.write_bytes(b"another test")
    second = fitlog.fit(path, holdout=other)
    assert fitlog.profile(before, "test") == fitlog.profile(first, "test") == fitlog.profile(second, "test")
    score, changed = first.pop("holdout"), second.pop("holdout")
    assert first == second == before
    assert changed["sha256"] == hashlib.sha256(other.read_bytes()).hexdigest()
    for key in ("lift_rmse_mps2", "drag_still_air_rmse_mps2"):
        assert score[key] < 1 < changed[key]
    json.dumps(changed, allow_nan=False)


def test_the_profile_flies_in_the_simulator(tmp_path):
    found = {"flight_s": 120, "sha256": "0" * 64, "keys": {"thrust_to_weight": 2.4, "motor_tau": 0.09, "drag_k": 0.22, "battery_wh": 50.0, "hover_w": 150.0, "efficiency": 1},
             "left_out": {}}
    path = tmp_path / "mine.cfg"
    path.write_text(fitlog.profile(found, "mine", 1.2, 0.2))
    out = tmp_path / "run"
    subprocess.run([str(runner.find_sim()), str(runner.scenario_path("nominal")), "--profile", str(path), "--seed", "1", "--out", str(out)], check=True, capture_output=True)
    summary = json.loads((out / "summary.json").read_text())
    assert summary["outcome"] == "completed" and "calibrated" in json.dumps(summary)


@pytest.mark.parametrize("name", ["crazyflie_2x", "crazyflie_21_brushless"])
def test_the_measured_profiles_fly(name, tmp_path):
    out = tmp_path / "run"
    plan = ["survey = 5 -5 25 5", "survey_spacing = 5", "altitude = 12", "cruise_speed = 2", "wind_speed = 0.5", "wind_gust = 0.1", "fence_radius = 100"]
    args = [part for line in plan for part in ("--set", line.replace(" = ", "="))]
    subprocess.run([str(runner.find_sim()), str(runner.scenario_path("nominal")), "--profile", str(runner.PACKAGE.parents[1] / "models" / f"{name}.cfg"),
                    *args, "--seed", "1", "--out", str(out)], check=True, capture_output=True)
    assert json.loads((out / "summary.json").read_text())["outcome"] == "completed"


def test_a_real_flight_if_it_has_been_downloaded():
    logs = sorted((runner.ROOT / "data" / "flightlogs").glob("*.ulg"))
    if not logs:
        pytest.skip("python -m kestrel_tools.flightlog downloads one")
    found = fitlog.fit(logs[0])
    assert 1.3 < found["keys"]["thrust_to_weight"] < 5
    if "hover_w" in found["keys"]:
        assert 60 < found["keys"]["hover_w"] < 400
    else:
        assert "battery" in found["left_out"]  # The public S500 has under two seconds of training hover.
    assert 0.05 < found["keys"]["drag_k"] < 0.6 and found["drag"]["error"] < found["drag"]["generic_error"]
