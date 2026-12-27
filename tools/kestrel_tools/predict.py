"""How well does the rotor model predict a real flight, and which aircraft numbers predict it best?

    python -m kestrel_tools.predict fit square.csv random.csv chirp.csv --profile models/crazyflie_21_brushless.cfg --output runs/mine.cfg
    python -m kestrel_tools.predict score melon.csv --profile runs/mine.cfg

From every moment of a recording, Kestrel's rotor model starts in the recorded state and flies half a second on
the rotor speeds (or motor commands) the aircraft recorded, never corrected. The score is how far it ends up from
the recorded position, velocity, attitude and body rates: the protocol of the nano-drone benchmark (Busetto et
al., arXiv 2512.14450). `naive` beside it says nothing changes at all.

`fit` changes only what a recording can show. Score the result on flights that were not in the fit.

It reads the CSV files of the nano-drone benchmark (motion capture and measured rotor speeds, 100 Hz), NanoBench
(motion capture and motor commands, 100 Hz) and NeuroBEM (motion capture and measured rotor speeds, 400 Hz).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .contingency import kestrel_py

PARTS = {"position_m": slice(0, 3), "velocity_mps": slice(3, 6), "attitude_rad": slice(6, 9), "rates_radps": slice(9, 12)}
FLIP = np.array([1.0, -1.0, -1.0])  # z up, y left to z down, y right, for world and body axes alike
# What a fit may change, and how: a share of the starting value, or metres to add to it.
SCALED = ("rotor_ct", "rotor_lift", "drag_k", "yaw_moment", "inertia.0", "inertia.1", "inertia.2")
SHIFTED = ("cg_m.0", "cg_m.1", "rotor_height_m")


@dataclass
class Recording:
    name: str
    sha256: str
    dt: float
    states: np.ndarray  # N x 13: position, velocity, quaternion (w x y z), body rates; NED world, FRD body
    rotors: np.ndarray  # N x 4, front right first, then clockwise from above: rad/s, or a share of full thrust
    measured: bool      # rotor speeds, not commands


def load(path):
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        names = [n.strip().lstrip("#").strip() for n in f.readline().split(",")]
    data = np.genfromtxt(path, delimiter=",", skip_header=1, ndmin=2)
    column = {n: data[:, i] for i, n in enumerate(names)}
    take = lambda *keys: np.column_stack([column[k] for k in keys])
    if "m1_rads" in column:
        p, v, w = take("x", "y", "z"), take("vx", "vy", "vz"), take("wx", "wy", "wz")
        rotors, measured = take("m1_rads", "m2_rads", "m3_rads", "m4_rads"), True
    elif "mot 1" in column:  # velocity in body axes; motors back right, front right, back left, front left
        p, w = take("pos x", "pos y", "pos z"), take("ang vel x", "ang vel y", "ang vel z")
        v = np.einsum("nij,nj->ni", matrices(take("qw", "qx", "qy", "qz")), take("vel x", "vel y", "vel z"))
        rotors, measured = take("mot 2", "mot 1", "mot 3", "mot 4"), True
    elif "motor_motor_m1" in column:
        p, v, w = take("px", "py", "pz"), take("vx", "vy", "vz"), take("imu_gyro_x", "imu_gyro_y", "imu_gyro_z")
        rotors, measured = take(*(f"motor_motor_m{i}" for i in (1, 2, 3, 4))) / 65535, False
    else:
        raise ValueError(f"{path.name} is none of the known formats")
    q = take("qw", "qx", "qy", "qz") * np.r_[1.0, FLIP]
    states = np.column_stack([p * FLIP, v * FLIP, q, w * FLIP])
    dt = float(np.median(np.diff(column["t"])))
    if len(states) < 100 or not np.isfinite(states).all() or not np.isfinite(rotors).all() or not 0 < dt <= 0.1:
        raise ValueError(f"{path.name} has gaps, or is too short")
    return Recording(path.stem, hashlib.sha256(path.read_bytes()).hexdigest(), round(dt, 6), states, rotors, measured)


def matrices(q):
    """Body-to-world matrices for quaternions (w, x, y, z)."""
    w, x, y, z = (q / np.linalg.norm(q, axis=-1, keepdims=True)).T
    return np.stack([np.stack([1 - 2*(y*y + z*z), 2*(x*y - w*z), 2*(x*z + w*y)], -1),
                     np.stack([2*(x*y + w*z), 1 - 2*(x*x + z*z), 2*(y*z - w*x)], -1),
                     np.stack([2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x*x + y*y)], -1)], -2)


def turn(truth, guess):
    """The rotation from one attitude to another as a vector: its length is the angle between them (rad)."""
    a, b = (q / np.linalg.norm(q, axis=-1, keepdims=True) for q in (truth, guess))
    w = np.sum(a * b, -1)
    v = a[..., :1] * b[..., 1:] - b[..., :1] * a[..., 1:] - np.cross(a[..., 1:], b[..., 1:])
    size = np.linalg.norm(v, axis=-1)
    angle = 2 * np.arctan2(size, np.abs(w))
    return v * (np.where(w < 0, -1, 1) * angle / np.maximum(size, 1e-12))[..., None]


def differences(truth, guess):
    """Predicted less recorded motion, 12 numbers: position, velocity, attitude (a rotation vector), rates."""
    return np.concatenate([guess[..., :6] - truth[..., :6], turn(truth[..., 6:10], guess[..., 6:10]), guess[..., 10:] - truth[..., 10:]], -1)


def predictions(profile, recording, starts, steps, lead=0.0):
    return kestrel_py().predict(profile, recording.states, recording.rotors, starts, steps, recording.dt, recording.measured, lead)


def future(recording, starts, steps):
    return recording.states[np.asarray(starts)[:, None] + np.arange(1, steps + 1)]


def scores(errors):
    """The benchmark's table row from errors windows x steps x 12: the mean size of each error after 1, 10 and all
    steps, and `sum`, its total over every step."""
    out = {}
    for part, axes in PARTS.items():
        mean = np.linalg.norm(errors[..., axes], axis=-1).mean(0)
        out[part] = {"h1": float(mean[0]), "h10": float(mean[min(9, len(mean) - 1)]), "end": float(mean[-1]), "sum": float(mean.sum())}
    return out


def evaluate(profile, recordings, seconds=0.5, lead=0.0):
    """Kestrel's and the naive model's scores, every moment of every recording a start, all counted alike."""
    model, naive = [], []
    for r in recordings:
        steps = round(seconds / r.dt)
        starts = np.arange(len(r.states) - steps)
        truth = future(r, starts, steps)
        model.append(differences(truth, predictions(profile, r, starts, steps, lead)))
        naive.append(differences(truth, np.repeat(r.states[starts][:, None], steps, 1)))
    return {"windows": sum(map(len, model)), "kestrel": scores(np.concatenate(model)), "naive": scores(np.concatenate(naive))}


def settings(text):
    """A profile's keys and values."""
    lines = (line.split("#", 1)[0] for line in text.splitlines())
    return {k.strip(): v.strip() for k, v in (line.split("=", 1) for line in lines if "=" in line)}


def changed(profile, change):
    """`profile` with a vector of changes, one for each of SCALED and SHIFTED."""
    keys = dict(profile)
    for name, x in zip((*SCALED, *SHIFTED), change):
        key, _, axis = name.partition(".")
        numbers = keys[key].split()
        i = int(axis or 0)
        numbers[i] = f"{float(numbers[i]) * np.exp(x) if name in SCALED else float(numbers[i]) + x:.9g}"
        keys[key] = " ".join(numbers)
    return keys


def write(keys):
    return "\n".join(f"{k} = {v}" for k, v in keys.items()) + "\n"


def fit(profile, recordings, seconds=0.5, windows=3000, rounds=12):
    """The aircraft numbers whose predictions of these recordings are off least, and the recordings' `lead`.

    Damped Gauss-Newton on the benchmark's own score: the size of each kind of error over the naive model's,
    added up. A window's weight is one over its error's size, so a few wild moments do not decide the fit.
    """
    start = {"rotor_ct": "0.0125", "rotor_lift": "0.53", "drag_k": "0.16", "cg_m": "0 0", **profile}
    start.setdefault("rotor_height_m", f"{0.12 * float(start['arm_m']):.6g}")
    jobs = []
    total = sum(len(r.states) for r in recordings)
    for r in recordings:
        steps = round(seconds / r.dt)
        starts = np.unique(np.linspace(0, len(r.states) - steps - 1, max(2, round(windows * len(r.states) / total))).astype(int))
        looks = np.unique(np.round(np.array([0.1, 0.2, 0.4, 0.7, 1.0]) * steps).astype(int)) - 1
        truth = future(r, starts, steps)[:, looks]
        jobs.append((r, starts, steps, looks, truth, differences(truth, np.repeat(r.states[starts][:, None], len(looks), 1))))
    size = lambda e: np.stack([np.linalg.norm(e[..., axes], axis=-1) for axes in PARTS.values()], -1)
    scale = size(np.concatenate([job[-1] for job in jobs])).mean((0, 1))

    def errors(x):
        text = write(changed(start, x[:-1]))
        return np.concatenate([differences(truth, predictions(text, r, starts, steps, x[-1])[:, looks]) for r, starts, steps, looks, truth, _ in jobs])

    def cost(e):
        return float((size(e) / scale).mean())

    unit = np.r_[np.full(len(SCALED), 1.0), np.full(len(SHIFTED), 0.1 * float(start["arm_m"])), 0.01]  # one step's natural size
    x, damping = np.zeros(len(unit)), 1e-3
    e = errors(x)
    history = [cost(e)]
    for _ in range(rounds):
        weight = np.repeat(1 / np.sqrt(np.maximum(size(e), 0.02 * scale) * scale), 3, axis=-1)
        slopes = np.stack([((errors(x + 1e-3 * step) - e) / 1e-3 * weight).ravel() for step in np.diag(unit)], -1)
        normal, pull = slopes.T @ slopes, slopes.T @ (e * weight).ravel()
        for _ in range(6):
            step = -np.linalg.solve(normal + damping * np.diag(np.diag(normal) + 1e-9), pull)
            tried = x + unit * np.clip(step, -0.5, 0.5)
            try:
                after = errors(tried)
            except (RuntimeError, ValueError):  # numbers no aircraft has
                after = None
            if after is not None and cost(after) < history[-1]:
                break
            damping *= 10
        else:
            break
        x, e, damping = tried, after, max(damping / 10, 1e-6)
        history.append(cost(e))
        if history[-2] - history[-1] < 1e-5 * history[-1]:
            break
    return changed(start, x[:-1]), float(x[-1]), history


def table(result):
    rows = [f"{'':10}" + "".join(f"{part:>38}" for part in PARTS), f"{'':10}" + f"{'h=1':>11}{'h=10':>9}{'end':>9}{'sum':>9}" * len(PARTS)]
    for model in ("naive", "kestrel"):
        rows.append(f"{model:10}" + "".join(f"{s['h1']:11.4f}{s['h10']:9.4f}{s['end']:9.4f}{s['sum']:9.4f}" for s in result[model].values()))
    return "\n".join(rows)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("fit", "score"))
    p.add_argument("recordings", nargs="+", type=Path)
    p.add_argument("--profile", type=Path, required=True, help="the aircraft; for a fit, where to start: it needs mass_kg, arm_m, rotor_radius_m, inertia and yaw_moment")
    p.add_argument("--output", type=Path, help="fit: the fitted profile. score: the scores as JSON")
    p.add_argument("--lead", type=float, help="s the recording stamps its rotors late; a fitted profile's own by default")
    p.add_argument("--seconds", type=float, default=0.5, help="how far ahead to predict")
    a = p.parse_args(argv)
    if a.what == "fit" and not a.output:
        p.error("fit needs --output")
    recordings = [load(path) for path in a.recordings]
    if len({r.sha256 for r in recordings}) < len(recordings):
        p.error("the same recording is given twice")
    text = a.profile.read_text(encoding="utf-8")
    notes = a.profile.with_suffix(".fit.json")
    fitted = json.loads(notes.read_text(encoding="utf-8")) if notes.exists() else {}
    if a.what == "fit":
        keys, lead, history = fit(settings(text), recordings, a.seconds)
        keys.update(profile_status="calibrated", profile_id=a.output.stem,
                    profile_source="kestrel_tools.predict, fitted to " + " ".join(r.name for r in recordings))
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(write(keys), encoding="utf-8")
        a.output.with_suffix(".fit.json").write_text(json.dumps(
            {"lead_s": lead, "cost": history, "fitted_to": {r.name: r.sha256 for r in recordings}}, indent=2) + "\n", encoding="utf-8")
        print(a.output.read_text(encoding="utf-8") + f"# the recordings stamp the rotors {1000 * lead:.1f} ms late")
        return
    for r in recordings:
        if r.sha256 in fitted.get("fitted_to", {}).values():
            print(f"warning: {r.name} was in the fit, so this is not a held-out score")
    result = evaluate(text, recordings, a.seconds, fitted.get("lead_s", 0.0) if a.lead is None else a.lead)
    print(f"{result['windows']} predictions of {a.seconds} s\n" + table(result))
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
