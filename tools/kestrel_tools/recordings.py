"""Cross-dataset IMU-only validation. Run python -m kestrel_tools.recordings --help."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import euroc, recorded_imu as source, runner, validation
from .sensor_profiles import SensorProfile

# The four Studio sequences were already used in development. Pin both IMU and reference.
HOLDOUT = {
    "V2_01_easy": {"imu.csv": "d8df41e85c12761104043264a61054ad4bfa19087886e847f4e0412a19cd1633",
                   "groundtruth.csv": "315807fd7d91868ed6085a3d8fde40315842135f13199ed83e2e6270eb5b5126"},
    "MH_04_difficult": {"imu.csv": "330c25e4532c1f27853d0eeee06968d5c4c00c16be1187fdcfd909cfe060360c",
                        "groundtruth.csv": "c13de3d5ba9ead60688505d4773286c290fa642264943c88aa182d0eac9f4960"},
    "V2_03_difficult": {"imu.csv": "55911f078feea76eb5bdeb97c9ebbebb679de39c4dd44c50e81064d5d8cf77f6",
                        "groundtruth.csv": "2c273cf35909c4ca7786137cf63f04cf292ca13da48c406c72b8e96a2b1372e5"},
    "MH_03_medium": {"imu.csv": "5defd7c9770344df34ebbd5805264341f8a4920c13a22e1b9ef8607168cad02e",
                     "groundtruth.csv": "7e52fd28088b0d428509cc365fbb44ed5d910e5174ac155e1d987923c056000f"},
}
SECONDS = 5
TRIALS = 16
GRID = np.linspace(0, SECONDS, 51)
RESULTS = runner.ROOT / "docs/results"


def development_pins():
    previous = json.loads((RESULTS / "validation.json").read_text(encoding="utf-8"))
    return {log["sequence"]: log["sha256"] for log in previous["logs"]}


def calibration(data: Path, fetch=False):
    """One vote per development flight. Never open the holdouts' bias columns."""
    pins = development_pins()
    medians = []
    for name in validation.RECORDINGS:
        if name in HOLDOUT:
            raise ValueError("calibration and holdouts must be disjoint")
        folder = euroc.fetch(name, data) if fetch else data / name
        path = folder / "groundtruth.csv"
        if source.digest(path) != pins[name]["groundtruth.csv"]:
            raise ValueError(f"{name}: calibration digest differs from published sequence")
        biases = np.loadtxt(path, delimiter=",", usecols=range(11, 17), ndmin=2)
        if not len(biases) or not np.isfinite(biases).all():
            raise ValueError(f"{name}: invalid reference bias")
        medians.append(np.median(biases, axis=0))
    return np.median(medians, axis=0)


def recordings(data: Path, bags: Path, fetch: bool):
    """Produce [seconds, gyro xyz, accel xyz] and [seconds, xyz, wxyz, velocity xyz] in z-up."""
    for name, title, bag, ref, topic, url in [
        ("runehamar", "Runehamar tunnel", "runehamar.bag", "runehamar.tum",
         "/vectornav_driver_node/imu/data", source.NTNU),
        ("fyllingsdalen", "Fyllingsdalen tunnel", "fyllingsdalen.bag", "fyllingsdalen.tum",
         "/vectornav_driver_node/imu/data", source.NTNU),
        ("bull-rock", "Bull Rock Cave", "bull.bag", "trajectory_groundtruth.txt",
         "/uav63/os1_cloud_node/imu", source.CTU),
    ]:
        cave = name == "bull-rock"
        imu = source.read_imu(source.acquire(bags, bag, fetch), topic, prefix=cave)
        poses = np.loadtxt(source.acquire(bags, ref, fetch))
        gt = poses[:, [0, 1, 2, 3, 7, 4, 5, 6]]
        yield dict(id=name, title=title, split="External", source=url, topic=topic,
                   dataset="CTU MRS" if cave else "NTNU ARL", aircraft="UAV63" if cave else "Hornbill",
                   reference="LiDAR scan registration" if cave else "Leica prism + onboard IMU",
                   sha256={key: source.FILES[key][2] for key in [bag, ref]}), imu, gt

    pins = development_pins()
    for name in (*HOLDOUT, *validation.RECORDINGS):
        folder = euroc.fetch(name, data) if fetch else data / name
        hashes = {f: source.digest(folder / f) for f in ("imu.csv", "groundtruth.csv")}
        expected = HOLDOUT[name] if name in HOLDOUT else pins[name]
        if any(hashes[key] != expected[key] for key in hashes):
            raise ValueError(f"{name}: input digest differs from published sequence")
        imu = np.loadtxt(folder / "imu.csv", delimiter=",")
        gt = np.loadtxt(folder / "groundtruth.csv", delimiter=",", usecols=range(11))
        for series in imu, gt:
            series[:, 0] *= 1e-9
        hall = name.startswith("MH")
        yield dict(id=name, title=name, dataset="ETH EuRoC", aircraft="AscTec Firefly",
                   reference="Leica + inertial estimate" if hall else "Vicon + inertial estimate",
                   split="Holdout" if name in HOLDOUT else "Development", source="https://doi.org/10.3929/ethz-b-000690084",
                   sha256=hashes), imu, gt


def check(series, columns):
    if series.ndim != 2 or len(series) < 2 or series.shape[1] not in columns:
        raise ValueError("invalid recording shape")
    if not np.isfinite(series).all() or np.any(np.diff(series[:, 0]) <= 0):
        raise ValueError("samples must be finite and strictly time-ordered")


def velocity(poses):
    """TUM has no velocity. Use only past displacements over at least 250 ms, never across gaps."""
    t = poses[:, 0]
    prev = np.searchsorted(t, t - .25, side="right") - 1
    segment = np.cumsum(np.r_[0, np.diff(t) > .25])
    valid = (prev >= 0) & (segment[prev] == segment)
    a, b = poses[valid], poses[prev[valid]]
    return np.column_stack([a, (a[:, 1:4] - b[:, 1:4]) / (a[:, :1] - b[:, :1])])


def windows(imu, gt):
    """Non-overlapping five-second intervals. Anchor at a reference pose, hold IMU samples left."""
    ti, tr = imu[:, 0], gt[:, 0]
    i = np.searchsorted(tr, ti[0])
    while i < len(tr) and tr[i] + SECONDS <= min(ti[-1], tr[-1]):
        start, end = tr[i], tr[i] + SECONDS
        j = np.searchsorted(tr, end)
        left = np.searchsorted(ti, start, side="right") - 1
        right = np.searchsorted(ti, end)
        measured, reference = imu[left:right + 1].copy(), gt[i:j + 1].copy()
        i = j
        if np.diff(measured[:, 0]).max() > .05 or np.diff(reference[:, 0]).max() > .25:
            yield None
            continue
        measured[0, 0], measured[-1, 0] = start, end
        for series in measured, reference:
            series[:, 0] = np.rint((series[:, 0] - start) * 1e9)
        yield start - ti[0], measured, reference


def replay(binary, folder, measured, reference, seed, offset=None):
    for name, samples in (("imu", measured), ("groundtruth", reference)):
        np.savetxt(folder / f"{name}.csv", samples, delimiter=",", fmt="%.17g")
    args = [str(binary), str(folder), "--mode", "coast", "--seed", str(seed), "--out", str(folder)]
    if offset is not None:
        args += ["--imu-study", " ".join(f"{x:.17g}" for x in offset)]
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, timeout=30)
    raw = np.loadtxt(folder / "coast.csv", skiprows=1, delimiter=",")
    check(raw, (7,))
    if raw[0, 0] != 0 or raw[-1, 0] != SECONDS:
        raise ValueError("incomplete replay")
    return np.column_stack([np.interp(GRID, raw[:, 0], col) for col in raw[:, 1:].T])


def continuous_replay(binary: Path, folder: Path, imu: np.ndarray, gt: np.ndarray, *,
                      vo: Path | None = None, seed: int = 1, mode: str = "coast",
                      profile: SensorProfile | None = None) -> np.ndarray:
    """Continuous IMU and reference arrays in nanoseconds, as in the native EuRoC files."""
    check(imu, (7,))
    check(gt, (8, 11))
    if gt.shape[1] == 8:
        gt = gt.copy()
        gt[:, 0] *= 1e-9
        gt = velocity(gt)
        check(gt, (11,))
        gt[:, 0] = np.rint(gt[:, 0] * 1e9)
        imu = imu[(imu[:, 0] >= gt[0, 0]) & (imu[:, 0] <= gt[-1, 0])]
        check(imu, (7,))
    folder.mkdir(parents=True, exist_ok=True)
    for name, samples in (("imu", imu), ("groundtruth", gt)):
        np.savetxt(folder / f"{name}.csv", samples, delimiter=",", fmt="%.17g")
    cmd = [str(binary), str(folder), "--mode", mode, "--seed", str(seed), "--out", str(folder)]
    if profile is not None:
        if not profile.frozen or mode != "recorded":
            raise ValueError("continuous calibration requires recorded mode and a frozen profile")
        params = (profile.rate_hz, profile.accel_noise, profile.gyro_noise, profile.accel_bias_rw, profile.gyro_bias_rw,
                  profile.clock_bias_s, profile.clock_drift_ppm, *profile.metadata.get("gyro_bias", [0, 0, 0]))
        cmd.extend(["--calibration", " ".join("-1" if v is None else f"{v:.17g}" for v in params)])
    if vo is not None:
        cmd.extend(["--vo", str(vo)])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, timeout=120)
    out_csv = folder / ("coast.csv" if mode == "coast" else "telemetry.csv")
    result = np.loadtxt(out_csv, skiprows=1, delimiter=",", ndmin=2)
    check(result, (7,) if mode == "coast" else (23,))
    return result


def rms(values, axis=None):
    return np.sqrt(np.mean(np.square(values), axis=axis))


def evaluate(meta, imu, gt, binary, folder, offset=None):
    check(imu, (7,))
    check(gt, (8, 11))
    norm = np.linalg.norm(gt[:, 4:8], axis=1)
    if np.any(abs(norm - 1) > .01):
        raise ValueError("invalid reference orientation")
    gt = gt.copy()
    gt[:, 4:8] /= norm[:, None]
    duration = imu[-1, 0] - imu[0, 0]
    overlap = min(imu[-1, 0], gt[-1, 0]) - max(imu[0, 0], gt[0, 0])
    accel = np.linalg.norm(imu[:, 4:], axis=1)
    gyro = np.linalg.norm(imu[:, 1:4], axis=1)
    result = dict(meta, samples=len(imu), duration=round(duration, 3), hz=round((len(imu)-1)/duration, 2),
                  accel_rms=round(rms(accel), 3), gyro_rms=round(rms(gyro), 4),
                  overlap=round(max(0, overlap), 3), windows=0, gaps=0)
    if overlap <= 0:
        result.update(status="Unscored", reason="Sensor and reference timestamps do not overlap.",
                      start_offset_days=round((imu[0, 0]-gt[0, 0])/86400, 2))
        return result
    if gt.shape[1] == 8:
        gt = velocity(gt)
    errors, details, starts, study = [], [], [], []
    for number, window in enumerate(windows(imu, gt), start=1):
        if window is None:
            result["gaps"] += 1
            continue
        start, measured, reference = window
        xy = replay(binary, folder, measured, reference, number, offset)
        if offset is not None:
            trials = np.loadtxt(folder / "imu-study.csv", skiprows=1, delimiter=",")
            if trials.shape != (TRIALS, 3) or not np.isfinite(trials).all() or (trials < 0).any():
                raise ValueError("invalid paired IMU study")
            study.append(rms(trials, axis=0))
        xy -= np.tile(xy[0, :2].copy(), 3)
        baseline = GRID[:, None] * reference[0, 8:10] * [1, -1]
        errors.append(np.column_stack([np.linalg.norm(path - xy[:, :2], axis=1)
                                       for path in (xy[:, 2:4], xy[:, 4:6], baseline)]))
        starts.append(round(start, 3))
        # Only the BSD-licensed tunnel flights get individual position and sensor traces.
        if meta["id"] in ("runehamar", "fyllingsdalen"):
            idx = np.searchsorted(measured[:, 0], GRID * 1e9, side="right") - 1
            motion = [np.linalg.norm(measured[idx, cols], axis=1) for cols in (slice(4, 7), slice(1, 4))]
            details.append(np.column_stack([xy, *motion]).round(4).tolist())
    if not errors:
        return dict(result, status="Unscored", reason="No complete windows with continuous measurements.")
    errors = np.array(errors)
    end = errors[:, -1]
    result.update(status="Scored", windows=len(errors), starts=starts,
                  endpoint_rms=rms(end, axis=0).round(5).tolist(),
                  endpoint_max=end.max(axis=0).round(5).tolist(),
                  endpoint=end.round(5).tolist(), curve=rms(errors, axis=0).round(5).tolist())
    if details:
        result["traces"] = details
    if study:
        result["profile_window_rms"] = np.round(study, 5).tolist()
        result["profile_rms"] = rms(study, axis=0).round(5).tolist()
    return result


def benchmark(data, bags, fetch=False):
    binary = runner.find_sim("kestrel_replay")
    offset = calibration(data, fetch)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for meta, imu, gt in recordings(data, bags, fetch):
            row = evaluate(meta, imu, gt, binary, Path(tmp), offset if meta["id"] in HOLDOUT else None)
            print(row["id"], row["status"], row["windows"], row.get("endpoint_rms", row.get("reason")))
            rows.append(row)
    return dict(protocol="imu-coast-v1", seconds=SECONDS, time=GRID.round(1).tolist(),
                study=dict(profiles=["Default", "RotorS", "RotorS + EuRoC"], trials=TRIALS,
                           training=list(validation.RECORDINGS), gyro_rad_s=offset[:3].round(9).tolist(),
                           accel_m_s2=offset[3:].round(9).tolist()),
                series=["Recorded IMU", "Synthetic IMU", "Constant velocity"],
                trace_columns=["reference_x", "reference_y", "estimate_x", "estimate_y", "sim_x", "sim_y",
                               "accel_magnitude_m_s2", "gyro_magnitude_rad_s"],
                notice=(runner.ROOT / "dashboard/live/ntnu-notice.txt").read_text(encoding="utf-8"),
                rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split(".")[0])
    parser.add_argument("--data", type=Path, default=runner.ROOT / "data/euroc")
    parser.add_argument("--bags", type=Path, default=runner.ROOT / "data/recordings")
    parser.add_argument("--fetch", action="store_true", help="Download missing pinned inputs (~19 GB from scratch)")
    parser.add_argument("--output", type=Path, default=RESULTS / "recordings.json")
    args = parser.parse_args()
    report = benchmark(args.data, args.bags, args.fetch)
    encoded = json.dumps(report, allow_nan=False, separators=(",", ":"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(encoded + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
