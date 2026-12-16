"""Fit two identifiable profile parameters and translate recorded weather to scenario keys."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def read(path, columns):
    data = np.genfromtxt(path, delimiter=",", names=True, ndmin=1)
    if not data.size or not set(columns).issubset(data.dtype.names):
        raise ValueError("expected CSV columns " + ", ".join(columns))
    values = np.vstack([data[key] for key in columns])
    if not np.isfinite(values).all() or np.any(np.diff(values[0]) <= 0):
        raise ValueError("need finite samples with strictly increasing times")
    return values


def response(path):
    """First order motor response and in-plane linear drag, from measured SI logs."""
    t, cmd, thrust, speed, drag = read(path, ["t_s", "command_n", "thrust_n", "speed_mps", "drag_mps2"])
    if len(t) < 10:
        raise ValueError("too few samples")
    return np.diff(thrust) / np.diff(t), cmd[:-1] - thrust[:-1], speed, drag


def calibrate(train, holdout):
    def digest(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest(train) == digest(holdout):
        raise ValueError("provide an independent holdout recording")
    rate, delta, speed, drag = response(train)
    if delta @ delta < 1e-8 or speed @ speed < 1e-8 or delta @ rate <= 0:
        raise ValueError("insufficient motor or drag excitation")
    tau, k = (delta @ delta) / (delta @ rate), -(speed @ drag) / (speed @ speed)
    if not (0 < tau <= 1 and 0 < k <= 5):
        raise ValueError("nonphysical fit")
    r, d, v, a = response(holdout)
    if d @ d < 1e-8 or v @ v < 1e-8:
        raise ValueError("insufficient holdout excitation")
    def score(lag, coefficient):
        return dict(motor_rate_rmse_n_s=float(np.sqrt(np.mean((r - d / lag)**2))),
                    drag_rmse_mps2=float(np.sqrt(np.mean((a + coefficient * v)**2))))
    return dict(motor_tau=float(tau), drag_k=float(k), held_out=score(tau, k), generic=score(.04, .35),
                train_sha256=digest(train), holdout_sha256=digest(holdout))


def weather(path):
    t, speed, direction, temp, pressure, visibility, rain = read(path, [
        "t_s", "wind_mps", "from_deg", "temp_c", "pressure_pa", "visibility_m", "rain_mm_h"])
    if np.any((speed < 0) | (speed > 15)):
        raise ValueError("wind outside supported range")
    changes = ", ".join(f"{s:g} {angle:g}@{step:g}" for s, angle, step in zip(speed[1:], direction[1:], t[1:]-t[0]))
    return (f"atmosphere = 1\nambient_temp = {temp[0]}\nsea_pressure = {pressure[0]}\n"
            f"visibility = {visibility[0]}\nrain_mm_h = {rain[0]}\nwind_speed = {speed[0]}\n"
            f"wind_from = {direction[0]}\nwind_changes = {changes or 'none'}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--holdout", type=Path, help="fit a profile instead of importing weather")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.holdout:
        result = calibrate(args.log, args.holdout)
        args.output.with_suffix(".metrics.json").write_text(json.dumps(result, indent=2))
        args.output.write_text(f"profile_id = fit-{result['train_sha256'][:12]}\nprofile_status = calibrated\n"
                               f"profile_source = {result['train_sha256']}\nrotor_model = 1\n"
                               f"motor_tau = {result['motor_tau']}\ndrag_k = {result['drag_k']}\n")
    else:
        args.output.write_text(weather(args.log))
