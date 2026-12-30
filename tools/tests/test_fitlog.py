"""Fitting an aircraft from its flight log: known answers come back, and what a flight cannot show is left out."""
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


def test_the_profile_flies_in_the_simulator(tmp_path):
    found = {"flight_s": 120, "sha256": "0" * 64, "keys": {"thrust_to_weight": 2.4, "motor_tau": 0.09, "drag_k": 0.22, "battery_wh": 50.0, "hover_w": 150.0, "efficiency": 1},
             "left_out": {}}
    path = tmp_path / "mine.cfg"
    path.write_text(fitlog.profile(found, "mine", 1.2, 0.2))
    out = tmp_path / "run"
    subprocess.run([str(runner.find_sim()), str(runner.scenario_path("nominal")), "--profile", str(path), "--seed", "1", "--out", str(out)], check=True, capture_output=True)
    summary = json.loads((out / "summary.json").read_text())
    assert summary["outcome"] == "completed" and "calibrated" in json.dumps(summary)


@pytest.mark.parametrize("name", ["crazyflie_2x", "crazyflie_21_brushless", "crazyflie_21_benchmark", "crazyflie_21_nanobench"])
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
        pytest.skip("python -m kestrel_tools.flightlog --sample px4 downloads one")
    found = fitlog.fit(logs[0])
    assert 1.3 < found["keys"]["thrust_to_weight"] < 5 and 60 < found["keys"]["hover_w"] < 400
    assert 0.05 < found["keys"]["drag_k"] < 0.6 and found["drag"]["error"] < found["drag"]["generic_error"]
