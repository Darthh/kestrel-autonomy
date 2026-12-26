"""Match the simulated aircraft to a real one from its own flight log.

    python -m kestrel_tools.fitlog my_flight.ulg --output my_drone.cfg [--holdout second.ulg]
    kestrel_sim scenarios/nominal.cfg --profile my_drone.cfg

It reads a PX4 log (.ulg) of an ordinary multirotor flight and fits what such a log can show: how much
thrust full throttle gives over the weight, how fast the motors follow, how strongly the rotors drag
sideways, and what hovering costs the battery. The first 60 % of the time in the air is fitted. The final
40 % is validation data used to choose between fitted and generic lag and drag. Supply a separate
recording with --holdout to evaluate the frozen profile without changing it.

A log cannot show mass, inertia or arm length. Weigh and measure those, and pass --mass and --arm to use the
full rotor model. Fly gently and in little wind: hover for a minute, then fly a few 30 m legs at different
speeds, with some climbs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from .flightlog import read_ulog

GRAVITY = 9.80665
RATE = 50.0                                           # Hz everything is brought to
GENERIC = {"motor_tau": 0.04, "drag_k": 0.35}         # scenario.hpp and vehicle.hpp


def body_axes(q):
    """Body-to-NED matrices for unit quaternions (w, x, y, z)."""
    w, x, y, z = (q / np.linalg.norm(q, axis=1, keepdims=True)).T
    return np.stack([np.stack([1 - 2*(y*y + z*z), 2*(x*y - w*z), 2*(x*z + w*y)], -1),
                     np.stack([2*(x*y + w*z), 1 - 2*(x*x + z*z), 2*(y*z - w*x)], -1),
                     np.stack([2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x*x + y*y)], -1)], 1)


def load(path):
    """The flight on one clock: thrust command (0 to 1), specific force and velocity in body axes, power."""
    topics = read_ulog(Path(path))
    imu, att, pos = (topics.get(k) for k in ("sensor_combined", "vehicle_attitude", "vehicle_local_position"))
    thrust = topics.get("vehicle_thrust_setpoint")
    if thrust is not None:
        command_t, command = thrust["timestamp"], -np.asarray(thrust["xyz"])[:, 2]
    else:  # before PX4 1.13
        thrust = topics.get("vehicle_attitude_setpoint")
        command_t, command = (None, None) if thrust is None else (thrust["timestamp"], -np.asarray(thrust["thrust_body"])[:, 2])
    if any(t is None for t in (imu, att, pos, command)):
        raise ValueError("the log needs sensor_combined, vehicle_attitude, vehicle_local_position and a thrust setpoint")
    seconds = lambda stamps: np.asarray(stamps, dtype=float) * 1e-6
    start, end = max(seconds(t)[0] for t in (imu["timestamp"], att["timestamp"], pos["timestamp"], command_t)), \
        min(seconds(t)[-1] for t in (imu["timestamp"], att["timestamp"], pos["timestamp"], command_t))
    t = np.arange(start, end, 1 / RATE)
    if len(t) < 30 * RATE:
        raise ValueError("the log is shorter than 30 s")
    # Resample causally. Interpolating the last training row could use validation data.
    def held(stamps):
        return np.searchsorted(seconds(stamps), t, side="right") - 1

    # Average the accelerometer samples since the previous tick. Hold the last if none arrived.
    stop = held(imu["timestamp"]) + 1
    begin = np.minimum(np.r_[stop[0] - 1, stop[:-1]], stop - 1)
    total = np.vstack([np.zeros(3), np.cumsum(imu["accelerometer_m_s2"], axis=0, dtype=float)])
    force = (total[stop] - total[begin]) / (stop - begin)[:, None]
    axes = body_axes(np.asarray(att["q"], float)[held(att["timestamp"])])
    sample = held(pos["timestamp"])
    velocity = np.column_stack([pos[k] for k in ("vx", "vy", "vz")])[sample]
    height = -np.asarray(pos["z"], float)[sample]
    land = topics.get("vehicle_land_detected")
    air = height - np.minimum.accumulate(height) > 1.5
    if land is not None and len(land["timestamp"]):
        sample = held(land["timestamp"])
        air &= (sample >= 0) & (np.asarray(land["landed"])[sample] == 0)
    flight = {"t": t, "command": command[held(command_t)], "force": force, "velocity": velocity, "axes": axes, "air": air}
    battery = topics.get("battery_status")
    if battery is not None and len(battery["timestamp"]):
        clock = seconds(battery["timestamp"])
        sample = held(battery["timestamp"])
        watts = battery["voltage_v"] * battery["current_a"]
        used = np.r_[0., np.cumsum(np.diff(clock) * (watts[1:] + watts[:-1]) / 7200)]
        covered = (sample >= 0) & (t <= clock[-1])
        flight["power"] = np.where(covered, watts[sample], np.nan)
        flight["used_wh"] = np.where(covered, used[sample], np.nan)
        flight["left"] = np.where(covered, battery["remaining"][sample], np.nan)
        flight["current"] = np.where(covered, battery["current_a"][sample], np.nan)
    return flight


def lagged(command, tau):
    """A first-order motor following the command."""
    if tau <= 0:
        return command
    a, out, y = math.exp(-1 / (RATE * tau)), np.empty(len(command)), command[0]
    for i, u in enumerate(command):
        y = a * y + (1 - a) * u
        out[i] = y
    return out


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def calm(x, seconds=0.2, rows=None):
    """Smooth each contiguous selected interval separately, normalizing partial windows at its ends."""
    if rows is not None:
        edges = np.flatnonzero(np.diff(np.r_[False, rows, False]))
        return np.concatenate([calm(x[i:j], seconds) for i, j in edges.reshape(-1, 2)])
    window = np.ones(min(len(x), max(1, round(seconds * RATE))))
    counts = np.convolve(np.ones(len(x)), window, "same")
    return np.apply_along_axis(lambda a: np.convolve(a, window, "same") / counts, 0, x)


def fit_lift(f, fit, score):
    """Lift is in proportion to the command, through a motor lag: the gain and the lag."""
    if np.std(f["command"][fit]) < 0.004:
        return None  # nothing but hover: the lag does not show
    up = calm(-f["force"][:, 2], rows=fit)
    observed = calm(-f["force"][:, 2], rows=score)

    def one(tau):
        # Motor state is causal and persists across the split. The averaging windows do not.
        model = lagged(f["command"], tau)
        x = calm(model, rows=fit)
        gain = float(x @ up / (x @ x))
        return gain, rms(up - gain * x), model

    taus = np.round(np.arange(0.0, 0.301, 0.01), 3)
    errors = [one(tau)[1] for tau in taus]
    tau = float(taus[int(np.argmin(errors))])
    gain, _, x = one(tau)
    plain_gain, _, plain = one(GENERIC["motor_tau"])
    return {"motor_tau": tau, "gain": gain, "thrust_to_weight": gain / GRAVITY,
            "error": rms(observed - gain * calm(x, rows=score)),
            "generic_error": rms(observed - plain_gain * calm(plain, rows=score)), "at_edge": tau in (taus[0], taus[-1])}


def _lateral(f, mask):
    speeds = np.einsum("nji,nj->ni", f["axes"], f["velocity"])[:, :2]
    return calm(speeds, 0.5, mask), calm(f["force"][:, :2], 0.5, mask)


def fit_drag(f, fit, score):
    """Sideways force against sideways airspeed, with a steady wind and an accelerometer offset beside it."""
    def rows(mask):
        v, forces = _lateral(f, mask)
        north, east = calm(f["axes"][:, :2, :2], 0.5, mask).transpose(1, 0, 2)  # NED wind in body x and y
        n = len(v)
        x = np.zeros((2 * n, 5))
        x[:, 0] = -v.T.ravel()
        x[:, 1], x[:, 2] = north.T.ravel(), east.T.ravel()
        x[:n, 3], x[n:, 4] = 1, 1
        return x, forces.T.ravel(), v
    x, y, v = rows(fit)
    if rms(np.hypot(*v.T) - np.mean(np.hypot(*v.T))) < 0.7:
        return None  # it hardly moved
    p, *_ = np.linalg.lstsq(x, y, rcond=None)
    if not 0 < p[0] < 5:
        return None
    xs, ys, _ = rows(score)
    def with_drag(k):  # the wind and offsets still come from the fitted part, for either drag
        rest, *_ = np.linalg.lstsq(x[:, 1:], y - x[:, 0] * k, rcond=None)
        return rms(ys - xs[:, 0] * k - xs[:, 1:] @ rest)
    return {"drag_k": float(p[0]), "wind_mps": float(np.hypot(p[1], p[2]) / p[0]), "error": with_drag(p[0]), "generic_error": with_drag(GENERIC["drag_k"])}


def _power_rows(f, rows):
    covered = rows & f["air"] & np.isfinite(f["power"]) & np.isfinite(f["used_wh"]) & np.isfinite(f["left"])
    covered &= (f["power"] > 0) & (f["left"] >= 0) & (f["left"] <= 1)
    if "current" in f:
        covered &= f["current"] > 0.05
    return np.flatnonzero(covered), covered & (np.linalg.norm(f["velocity"], axis=1) < 1.0)


def fit_power(f, fit=None):
    """Electrical power in a hover, and the pack's energy from how the charge estimate fell."""
    if "power" not in f:
        return None
    air, hover = _power_rows(f, f["air"] if fit is None else fit)
    if hover.sum() < 5 * RATE:
        return None
    fell = f["left"][air[0]] - f["left"][air[-1]]
    used = f["used_wh"][air[-1]] - f["used_wh"][air[0]]
    if fell <= 0.05 or used <= 0:
        return None
    return {"battery_wh": float(used / fell), "hover_w": float(np.median(f["power"][hover]))}


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _evaluate(path, found):
    """Score only exported parameters. Assume still air and never estimate offsets on the test flight."""
    digest = _digest(path)
    if digest == found["sha256"]:
        raise ValueError("provide an independent holdout recording")
    f = load(path)
    air = f["air"]
    if air.sum() < 30 * RATE:
        raise ValueError("less than 30 s in the air in the holdout recording")
    keys = found["keys"]
    result = {"sha256": digest, "flight_s": float(air.sum() / RATE)}
    if "thrust_to_weight" in keys:
        cmd = lagged(f["command"], keys.get("motor_tau", GENERIC["motor_tau"]))
        predicted = keys["thrust_to_weight"] * GRAVITY * calm(cmd, rows=air)
        result["lift_rmse_mps2"] = rms(-calm(f["force"][:, 2], rows=air) - predicted)
    if "drag_k" in keys:
        v, forces = _lateral(f, air)
        result["drag_still_air_rmse_mps2"] = rms(forces + keys["drag_k"] * v)
    if "power" in f and "battery_wh" in keys:
        covered, hover = _power_rows(f, air)
        if hover.sum() >= 5 * RATE:
            result["hover_rmse_w"] = rms(f["power"][hover] - keys["hover_w"])
        if len(covered) > 1:
            first, last = covered[0], covered[-1]
            drop = (f["used_wh"][last] - f["used_wh"][first]) / keys["battery_wh"]
            result["charge_drop_abs_error"] = float(abs(f["left"][first] - f["left"][last] - drop))
    return result


def fit(path, holdout=None):
    """Fit on the first 60 % in the air, validate on the rest and optionally test on another log."""
    f = load(path)
    air = np.flatnonzero(f["air"])
    if len(air) < 30 * RATE:
        raise ValueError("less than 30 s in the air")
    cut = air[int(0.6 * len(air))]
    early, late = f["air"] & (np.arange(len(f["t"])) < cut), f["air"] & (np.arange(len(f["t"])) >= cut)
    found = {"flight_s": len(air) / RATE, "fit_s": float(early.sum() / RATE), "validation_s": float(late.sum() / RATE),
             "sha256": _digest(path), "keys": {}, "left_out": {}}
    lift, drag, power = fit_lift(f, early, late), fit_drag(f, early, late), fit_power(f, early)
    if lift:
        found["lift"] = lift
        found["keys"]["thrust_to_weight"] = round(lift["thrust_to_weight"], 3)
        if lift["at_edge"] or lift["error"] >= lift["generic_error"]:
            found["left_out"]["motor_tau"] = "did not predict the rest of the flight better than the generic lag"
        else:
            found["keys"]["motor_tau"] = lift["motor_tau"]
    else:
        found["left_out"]["thrust_to_weight"] = found["left_out"]["motor_tau"] = "the thrust hardly changed"
    if drag and drag["error"] < drag["generic_error"]:
        found["keys"]["drag_k"] = round(drag["drag_k"], 4)
    else:
        found["left_out"]["drag_k"] = "it hardly moved" if drag is None else "did not predict the rest of the flight better than the generic drag"
    if drag:
        found["drag"] = drag
    if power and round(power["battery_wh"], 1) > 0 and round(power["hover_w"], 1) > 0:
        found["keys"].update(battery_wh=round(power["battery_wh"], 1), hover_w=round(power["hover_w"], 1), efficiency=1)
    else:
        found["left_out"]["battery"] = "training needs measured current, 5 s of hover and over 5% charge used"
    if not 1.06 < found["keys"].get("thrust_to_weight", 2) <= 10:
        found["left_out"]["thrust_to_weight"] = f"{found['keys'].pop('thrust_to_weight')} is not believable"
    if holdout is not None:
        found["holdout"] = _evaluate(holdout, found)
    return found


def profile(found, name, mass=None, arm=None):
    lines = [f"# kestrel_tools.fitlog used {found['flight_s']:.0f} s of flight. First 60% for fitting, final 40% for lag and drag validation.",
             "profile_schema = 1", f"profile_id = {name}", "profile_status = calibrated", f"profile_source = PX4 log sha256 {found['sha256']}"]
    lines += [f"{k} = {v}" for k, v in found["keys"].items()]
    if mass and arm:
        lines += ["rotor_model = 1", f"mass_kg = {mass}", f"arm_m = {arm}",
                  "# Inertia is scaled from the survey quad by mass and arm squared, not measured.",
                  "inertia = " + " ".join(f"{j * mass / 1.85 * (arm / 0.29) ** 2:.5g}" for j in (0.024, 0.025, 0.042))]
    lines += [f"# {k}: left at the generic value, {why}." for k, why in found["left_out"].items()]
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("log", type=Path)
    p.add_argument("--holdout", type=Path, help="independent PX4 log for testing the frozen profile")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--name", help="profile_id; the log's name by default")
    p.add_argument("--mass", type=float, help="kg, ready to fly")
    p.add_argument("--arm", type=float, help="m, from the middle to a motor")
    a = p.parse_args()
    if (a.mass is None) != (a.arm is None):
        p.error("--mass and --arm go together")
    try:
        found = fit(a.log, holdout=a.holdout)
    except ValueError as err:
        p.error(str(err))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(profile(found, a.name or a.log.stem, a.mass, a.arm), encoding="utf-8")
    a.output.with_suffix(".fit.json").write_text(json.dumps(found, indent=2), encoding="utf-8")
    print(a.output.read_text(encoding="utf-8"), end="")
    for part in ("lift", "drag"):
        if part in found:
            print(f"{part} validation error {found[part]['error']:.3f} m/s^2, {found[part]['generic_error']:.3f} with generic numbers")
    if "holdout" in found:
        print("Independent recording", json.dumps(found["holdout"], indent=2))


if __name__ == "__main__":
    main()
