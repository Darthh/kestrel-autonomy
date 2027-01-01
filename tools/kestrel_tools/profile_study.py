"""Freeze a stationary IMU/clock profile, then evaluate a separate flight continuously."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from . import recordings, runner
from .calibration import calibrate_stationary
from .clock_analysis import analyze_clock
from .recorded_imu import digest
from .sensor_profiles import load_profile, save_profile


def fit(imu, clocks=None):
    data = np.loadtxt(imu, delimiter=",")
    recordings.check(data, (7,))
    rate = 1e9 / np.median(np.diff(data[:, 0]))
    n = max(64, int(round(2 * rate)))
    # Prefer the quietest two seconds. Refuse to fit a flight that never rests.
    windows = (data[i:i + n] for i in range(0, len(data) - n + 1, max(1, n // 8)))
    quiet = min(windows, key=lambda a: np.std(a[:, 1:4], axis=0).max(), default=None)
    if (quiet is None or np.std(quiet[:, 1:4], axis=0).max() > .02 or
            np.std(quiet[:, 4:], axis=0).max() > .3 or
            abs(np.linalg.norm(quiet[:, 4:].mean(axis=0)) - 9.81) > .5 or
            np.linalg.norm(quiet[:, 1:4].mean(axis=0)) > .15 or
            np.max(np.diff(quiet[:, 0])) > 1.5e9 / rate):
        raise ValueError("no stationary IMU interval found")
    profile = calibrate_stationary(quiet, rate, source_sha256=digest(imu))
    profile.metadata.update(gyro_bias=quiet[:, 1:4].mean(axis=0).tolist(), start_ns=int(quiet[0, 0]))
    if clocks:
        pairs = np.loadtxt(clocks, delimiter=",")
        recordings.check(pairs, (2, 3))
        clock = analyze_clock(*pairs.T)
        profile.clock_bias_s = clock["offset_s"]
        profile.clock_drift_ppm = clock["drift_ppm"]
        profile.metadata["clock_sha256"] = digest(clocks)
    return profile


def drift(series):
    t = series[:, 0]
    error = np.linalg.norm(series[:, 1:4] - series[:, 8:11], axis=1)
    return dict(duration_s=float(t[-1]), final_m=float(error[-1]), rms_m=float(np.sqrt(np.mean(error**2))),
                drift_m={str(h): float(np.interp(h, t, error)) for h in (5, 30, 60) if t[-1] >= h})


def compare(folder, out, profile, vo=None):
    imu_file = folder / "imu.csv"
    sha = digest(imu_file)
    if not profile.frozen or not profile.source_sha256 or sha == profile.source_sha256:
        raise ValueError("use a frozen profile from a separate recording")
    imu = np.loadtxt(imu_file, delimiter=",")
    gt = np.loadtxt(folder / "groundtruth.csv", delimiter=",", usecols=range(11))
    binary = runner.find_sim("kestrel_replay")
    result = dict(imu_sha256=sha, trained_on=profile.source_sha256, vo_sha256=digest(vo) if vo else None)
    for name, model in (("default", None), ("calibrated", profile)):
        series = recordings.continuous_replay(binary, out / name, imu, gt, vo=vo, mode="recorded", profile=model)
        result[name] = drift(series)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flight", type=Path, help="Evaluation directory with imu.csv and groundtruth.csv, times in ns")
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--fit", type=Path, help="Separate IMU CSV for fitting")
    parser.add_argument("--clocks", type=Path, help="Paired capture,device[,arrival] times in seconds")
    parser.add_argument("--vo", type=Path, help="Recorded t_ns,vx,vy,vz,inliers")
    parser.add_argument("--out", type=Path, default=Path("runs/profile"))
    args = parser.parse_args()
    if args.clocks and not args.fit:
        parser.error("--clocks needs --fit")
    if args.fit:
        save_profile(fit(args.fit, args.clocks), args.profile)
    result = compare(args.flight, args.out, load_profile(args.profile), args.vo)
    report = json.dumps(result, indent=2, allow_nan=False)
    (args.out / "comparison.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
