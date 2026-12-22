"""Match the simulated aircraft to a real one from its own flight log.

    python -m kestrel_tools.fitlog my_flight.ulg --output my_drone.cfg
    kestrel_sim scenarios/nominal.cfg --profile my_drone.cfg

It reads a PX4 log (.ulg) of an ordinary multirotor flight and fits what such a log can show: how much
thrust full throttle gives over the weight, how fast the motors follow, how strongly the rotors drag
sideways, and what hovering costs the battery. The first 60 % of the time in the air is fitted. The rest
only scores the fit, against Kestrel's generic numbers. A value that does not predict the rest of the
flight better than the generic one is left out, and so is one the flight did not exercise.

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
    on_clock = lambda stamps, values: np.column_stack([np.interp(t, seconds(stamps), v) for v in np.atleast_2d(np.asarray(values, float).T)])
    # Average the accelerometer over each step: vibration is not thrust.
    smooth = np.ones(max(1, round(len(imu) / (seconds(imu["timestamp"])[-1] - seconds(imu["timestamp"])[0]) / RATE)))
    force = np.column_stack([np.convolve(a, smooth / len(smooth), "same") for a in np.asarray(imu["accelerometer_m_s2"], float).T])
    force = on_clock(imu["timestamp"], force)
    axes = body_axes(on_clock(att["timestamp"], att["q"]))
    velocity = on_clock(pos["timestamp"], np.column_stack([pos[k] for k in ("vx", "vy", "vz")]))
    held = np.clip(np.searchsorted(seconds(command_t), t, side="right") - 1, 0, None)  # a setpoint stands until the next
    height = -on_clock(pos["timestamp"], pos["z"])[:, 0]
    land = topics.get("vehicle_land_detected")
    landed = np.zeros(len(t), bool) if land is None else \
        np.asarray(land["landed"])[np.clip(np.searchsorted(seconds(land["timestamp"]), t, side="right") - 1, 0, None)] > 0
    flight = {"t": t, "command": command[held], "force": force, "velocity": velocity, "axes": axes, "air": ~landed & (height - np.min(height) > 1.5)}
    battery = topics.get("battery_status")
    if battery is not None and np.median(battery["current_a"]) > 0.05:
        flight["power"] = on_clock(battery["timestamp"], battery["voltage_v"] * battery["current_a"])[:, 0]
        flight["used_wh"] = np.interp(t, seconds(battery["timestamp"]), np.concatenate([[0.0], np.cumsum(
            0.5 * np.diff(seconds(battery["timestamp"])) * (battery["voltage_v"] * battery["current_a"])[1:]
            + 0.5 * np.diff(seconds(battery["timestamp"])) * (battery["voltage_v"] * battery["current_a"])[:-1]) / 3600]))
        flight["left"] = np.interp(t, seconds(battery["timestamp"]), battery["remaining"].astype(float))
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


def calm(x, seconds=0.2):
    """Averaged over a moment. Done to a model and to what it is compared with, it takes out vibration only."""
    n = max(1, round(seconds * RATE))
    return np.apply_along_axis(lambda a: np.convolve(a, np.ones(n) / n, "same"), 0, x)


def fit_lift(f, fit, score):
    """Lift is in proportion to the command, through a motor lag: the gain and the lag."""
    up = calm(-f["force"][:, 2])
    def one(tau, rows):
        x = calm(lagged(f["command"], tau))
        gain = float(x[rows] @ up[rows] / (x[rows] @ x[rows]))
        return gain, x
    if np.std(f["command"][fit]) < 0.004:
        return None  # nothing but hover: the lag does not show
    taus = np.round(np.arange(0.0, 0.301, 0.01), 3)
    errors = [rms(up[fit] - g * x[fit]) for g, x in (one(tau, fit) for tau in taus)]
    tau = float(taus[int(np.argmin(errors))])
    gain, x = one(tau, fit)
    plain_gain, plain = one(GENERIC["motor_tau"], fit)
    return {"motor_tau": tau, "gain": gain, "thrust_to_weight": gain / GRAVITY, "error": rms(up[score] - gain * x[score]),
            "generic_error": rms(up[score] - plain_gain * plain[score]), "at_edge": tau in (taus[0], taus[-1])}


def fit_drag(f, fit, score):
    """Sideways force against sideways airspeed, with a steady wind and an accelerometer offset beside it."""
    speeds, forces = calm(np.einsum("nji,nj->ni", f["axes"], f["velocity"])[:, :2], 0.5), calm(f["force"][:, :2], 0.5)
    def rows(mask):
        v = speeds[mask]
        north, east = f["axes"][mask][:, 0, :2], f["axes"][mask][:, 1, :2]  # a NED wind seen in body x and y
        n = len(v)
        x = np.zeros((2 * n, 5))
        x[:, 0] = -v.T.ravel()
        x[:, 1], x[:, 2] = north.T.ravel(), east.T.ravel()
        x[:n, 3], x[n:, 4] = 1, 1
        return x, forces[mask].T.ravel(), v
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


def fit_power(f):
    """Electrical power in a hover, and the pack's energy from how the charge estimate fell."""
    if "power" not in f:
        return None
    speed = np.linalg.norm(f["velocity"], axis=1)
    hover = f["air"] & (speed < 1.0)
    out = {}
    if hover.sum() > 5 * RATE:
        out["hover_w"] = float(np.median(f["power"][hover]))
    air = np.flatnonzero(f["air"])
    fell = f["left"][air[0]] - f["left"][air[-1]]
    if fell > 0.05:
        out["battery_wh"] = float((f["used_wh"][air[-1]] - f["used_wh"][air[0]]) / fell)
    return out if len(out) == 2 else None


def fit(path):
    """What the log shows about the aircraft, with the error of each part on the last 40 % of the flight."""
    f = load(path)
    air = np.flatnonzero(f["air"])
    if len(air) < 30 * RATE:
        raise ValueError("less than 30 s in the air")
    cut = air[int(0.6 * len(air))]
    early, late = f["air"] & (np.arange(len(f["t"])) < cut), f["air"] & (np.arange(len(f["t"])) >= cut)
    found = {"flight_s": len(air) / RATE, "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(), "keys": {}, "left_out": {}}
    lift, drag, power = fit_lift(f, early, late), fit_drag(f, early, late), fit_power(f)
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
    if power:
        found["keys"].update(battery_wh=round(power["battery_wh"], 1), hover_w=round(power["hover_w"], 1), efficiency=1)
    else:
        found["left_out"]["battery"] = "no current sensor, no hover, or too little charge used"
    if not 1.06 < found["keys"].get("thrust_to_weight", 2) <= 10:
        found["left_out"]["thrust_to_weight"] = f"{found['keys'].pop('thrust_to_weight')} is not believable"
    return found


def profile(found, name, mass=None, arm=None):
    lines = [f"# Fitted by kestrel_tools.fitlog to {found['flight_s']:.0f} s of flight. The last 40 % only scored the fit.",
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
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--name", help="profile_id; the log's name by default")
    p.add_argument("--mass", type=float, help="kg, ready to fly")
    p.add_argument("--arm", type=float, help="m, from the middle to a motor")
    a = p.parse_args()
    if (a.mass is None) != (a.arm is None):
        p.error("--mass and --arm go together")
    found = fit(a.log)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(profile(found, a.name or a.log.stem, a.mass, a.arm), encoding="utf-8")
    a.output.with_suffix(".fit.json").write_text(json.dumps(found, indent=2), encoding="utf-8")
    print(a.output.read_text(encoding="utf-8"), end="")
    for part in ("lift", "drag"):
        if part in found:
            print(f"{part}: off by {found[part]['error']:.3f} m/s^2 on the unseen part, {found[part]['generic_error']:.3f} with generic numbers")


if __name__ == "__main__":
    main()
