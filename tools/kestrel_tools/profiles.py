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
    return np.diff(t), np.diff(thrust), cmd[:-1] - thrust[:-1], speed, drag


def _step(dt, delta, lag):
    """How far the motor comes in dt towards a command held for it, delta away."""
    return delta * -np.expm1(-dt / lag)


def _lag(dt, step, delta):
    """The lag, up to 1 s, whose steps match. A longer one steps less, so bisect."""
    low, high = 1e-4, 1.0
    if not delta @ _step(dt, delta, high) <= delta @ step < delta @ _step(dt, delta, low):
        raise ValueError("nonphysical fit")
    for _ in range(60):
        middle = (low + high) / 2
        if delta @ _step(dt, delta, middle) > delta @ step:
            low = middle
        else:
            high = middle
    return high


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fit_motor(train, holdout):
    """Fit per-rotor speed response and static loads, then replay an independent command trace."""
    if digest(train) == digest(holdout):
        raise ValueError("provide an independent holdout recording")

    def bench(path):
        rows = read(path, ("t_s", "command_rpm", "rpm", "thrust_n", "torque_nm"))
        if len(rows[0]) < 10 or np.any(rows[1:] < 0):
            raise ValueError("need at least ten nonnegative RPM and load samples")
        delta = rows[1, :-1] - rows[2, :-1]
        if min(np.count_nonzero(delta > 0), np.count_nonzero(delta < 0)) < 3:
            raise ValueError("each recording needs rising and falling RPM")
        return rows, delta

    (t, cmd, rpm, thrust, torque), delta = bench(train)
    dt, step = np.diff(t), np.diff(rpm)
    up, down = (_lag(dt[m], step[m], delta[m]) for m in (delta > 0, delta < 0))
    squared = rpm**2
    kt, kq = (float(squared @ load / (squared @ squared)) for load in (thrust, torque))
    if not (kt > 0 and .0001 <= kq/kt <= .5):
        raise ValueError("nonphysical thrust or torque fit")
    params = dict(motor_rpm_max=float(cmd.max()), motor_tau_up=up, motor_tau_down=down,
                  thrust_per_rpm2=kt, torque_per_rpm2=kq)
    (t, cmd, rpm, thrust, torque), _ = bench(holdout)
    if cmd.max() > params["motor_rpm_max"]:
        raise ValueError("holdout exceeds fitted command range")
    modeled = np.empty_like(rpm)
    modeled[0] = rpm[0]
    for i, h in enumerate(np.diff(t)):
        d = cmd[i]-modeled[i]
        modeled[i+1] = modeled[i] + _step(h, d, up if d > 0 else down)

    def rms(x):
        return float(np.sqrt(np.mean(x[1:]**2)))

    return dict(parameters=params, train_sha256=digest(train), holdout_sha256=digest(holdout),
                held_out=dict(rpm_rmse=rms(modeled-rpm), thrust_rmse_n=rms(kt*modeled**2-thrust),
                              torque_rmse_nm=rms(kq*modeled**2-torque)))


def calibrate(train, holdout):
    if digest(train) == digest(holdout):
        raise ValueError("provide an independent holdout recording")
    dt, step, delta, speed, drag = response(train)
    if delta @ delta < 1e-8 or speed @ speed < 1e-8 or delta @ step <= 0:
        raise ValueError("insufficient motor or drag excitation")
    tau, k = _lag(dt, step, delta), -(speed @ drag) / (speed @ speed)
    if not 0 < k <= 5:
        raise ValueError("nonphysical fit")
    dt, r, d, v, a = response(holdout)
    if d @ d < 1e-8 or v @ v < 1e-8:
        raise ValueError("insufficient holdout excitation")
    def score(lag, coefficient):
        return dict(motor_rate_rmse_n_s=float(np.sqrt(np.mean(((r - _step(dt, d, lag)) / dt)**2))),
                    drag_rmse_mps2=float(np.sqrt(np.mean((a + coefficient * v)**2))))
    return dict(motor_tau=float(tau), drag_k=float(k), held_out=score(tau, k), generic=score(.04, .35),
                train_sha256=digest(train), holdout_sha256=digest(holdout))


def _euroc_windows(folder):
    """Time-align 200 Hz IMU specific force with reference velocity in the IMU frame."""
    paths = [Path(folder) / name for name in ("imu.csv", "groundtruth.csv")]
    imu, gt = (np.loadtxt(p, delimiter=",", ndmin=2) for p in paths)
    for data, cols in ((imu, 7), (gt, 17)):
        if (data.shape[1] != cols or len(data) < 200 or not np.isfinite(data).all() or
                np.any(np.diff(data[:, 0]) <= 0)):
            raise ValueError("expected time-ordered EuRoC measurements and reference")
    # Align to nearest IMU timestamp. Reject gaps and average over 100 ms for vibration.
    j = np.clip(np.searchsorted(imu[:, 0], gt[:, 0]), 1, len(imu)-1)
    j -= np.abs(imu[j-1, 0]-gt[:, 0]) < np.abs(imu[j, 0]-gt[:, 0])
    keep = np.abs(imu[j, 0]-gt[:, 0]) <= 2.5e6
    size = len(gt)//20*20
    good = keep[:size].reshape(-1, 20).all(axis=1)
    good &= np.ptp(gt[:size, 0].reshape(-1, 20), axis=1) <= 100e6
    if good.sum() < 10:
        raise ValueError("too little time overlap")
    quat = gt[:, 4:8]
    norm = np.linalg.norm(quat, axis=1, keepdims=True)
    if np.any(abs(norm-1) > .01):
        raise ValueError("invalid attitude quaternion")
    quat = quat/norm
    # Inverse quaternion rotation of the reference velocity.
    w, q, v = quat[:, :1], quat[:, 1:], gt[:, 8:11]
    velocity = v - 2*w*np.cross(q, v) + 2*np.cross(q, np.cross(q, v))
    force = imu[j, 4:7] - gt[:, 14:17]
    def average(x):
        return x[:size].reshape(-1, 20, 3).mean(axis=1)[good]
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    return average(velocity), average(force), hashes


def euroc_drag(train, holdout):
    """Fit a single in-plane acceleration coefficient. Never infer motors from an IMU alone."""
    speed, force, train_hash = _euroc_windows(train)
    # Assume calm indoor air and near-level flight on average. Freeze the inferred thrust
    # direction with the coefficient before examining a separate recording.
    axis = force.mean(axis=0)
    if not 8 < np.linalg.norm(axis) < 12:
        raise ValueError("cannot infer a steady thrust axis")
    axis /= np.linalg.norm(axis)

    def project(x):
        return x - np.outer(x @ axis, axis)

    def samples(v, f):
        v = project(v)
        if np.sum(v*v) < 1.:
            raise ValueError("insufficient lateral motion")
        return v, project(f)

    speed, force = samples(speed, force)
    k = -np.sum(speed*force) / np.sum(speed*speed)
    if not 0 < k <= 5:
        raise ValueError("nonphysical drag coefficient")
    v, f, test_hash = _euroc_windows(holdout)
    if set(train_hash) & set(test_hash):
        raise ValueError("hold out an independent sequence")
    v, f = samples(v, f)
    def score(drag):
        return float(np.sqrt(np.mean(np.sum((f + drag*v)**2, axis=1))))
    return dict(drag_k=float(k), axis=axis.tolist(), training_windows=len(speed), holdout_windows=len(v),
                held_out_rmse_mps2=score(k), generic_rmse_mps2=score(.35),
                train_sha256=train_hash, holdout_sha256=test_hash)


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
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--euroc-drag", action="store_true", help="fit only drag using two EuRoC directories")
    modes.add_argument("--motor", action="store_true", help="fit a rotor RPM profile with a second bench recording")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.motor:
        if not args.holdout:
            parser.error("--motor requires --holdout")
        result = fit_motor(args.log, args.holdout)
        args.output.with_suffix(".metrics.json").write_text(json.dumps(result, indent=2, allow_nan=False))
        args.output.write_text(f"profile_schema = 1\nprofile_id = rpm-{result['train_sha256'][:12]}\n"
                               f"profile_status = calibrated\nprofile_source = {result['train_sha256']}\nrotor_model = 1\n"
                               + "".join(f"{k} = {v}\n" for k, v in result["parameters"].items()))
    elif args.euroc_drag:
        if not args.holdout:
            parser.error("--euroc-drag requires --holdout")
        result = euroc_drag(args.log, args.holdout)
        args.output.with_suffix(".metrics.json").write_text(json.dumps(result, indent=2))
        args.output.write_text(f"profile_schema = 1\nprofile_id = euroc-drag-{result['train_sha256'][0][:12]}\n"
                               f"profile_status = calibrated\nprofile_source = EuRoC IMU {result['train_sha256'][0]}\n"
                               f"rotor_model = 1\ndrag_k = {result['drag_k']}\n")
    elif args.holdout:
        result = calibrate(args.log, args.holdout)
        args.output.with_suffix(".metrics.json").write_text(json.dumps(result, indent=2))
        args.output.write_text(f"profile_schema = 1\nprofile_id = fit-{result['train_sha256'][:12]}\nprofile_status = calibrated\n"
                               f"profile_source = {result['train_sha256']}\nrotor_model = 1\n"
                               f"motor_tau = {result['motor_tau']}\ndrag_k = {result['drag_k']}\n")
    else:
        args.output.write_text(weather(args.log))
