"""Other navigation programs on Kestrel's flights: record, let each find its way, score them all by the same rules.

    python benchmarks/estimators.py fly RUNS                    # fly and record (needs kestrel_sim and the decoded photos)
    python benchmarks/estimators.py run RUNS kiss_icp           # one program on every recording it has the sensors for
    python benchmarks/estimators.py score RUNS --out FILE       # score every path, print the tables and write the results file
    python benchmarks/estimators.py score                       # score docs/results/estimators.json again and rewrite the page

A program gets RUNS/<flight>/<seed>/sensors and gives back <program>.tum beside it: "t x y z qx qy qz qw", the airframe
(forward, right, down) in a frame of its own. docs/SCOREBOARD.md has the rules, and how to add a program.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS, PAGE = ROOT / "docs/results/estimators.json", ROOT / "docs/SCOREBOARD.md"
SEEDS = range(1, 6)
FLIGHTS = {
    # `start` (s): from here on the paths are scored, and here each is laid on the true one.
    "lidar_hall": {"scenario": "lidar_hall", "set": (), "sensor": "lidar0", "start": 0.4},
    # Over the bluffs of Torrey Pines on camera and IMU, without the map that Kestrel otherwise compares its pictures with.
    "camera_hills": {"scenario": "camera_flight", "sensor": "cam0", "start": 60.0,
                     "set": ("map_nav=0", "map_source=atlas:torrey-pines", "home=0 0", "survey=300 200 900 900", "duration=900", "fence_radius=1900")},
}
# `level`: it knows from an IMU which way is down, so only its place and heading are given to it at the start.
PROGRAMS = {
    "kestrel": {"label": "Kestrel", "uses": "{}, IMU, barometer, compass"},
    "rko_lio": {"label": "[RKO-LIO](https://github.com/PRBonn/rko_lio) 0.4.3", "uses": "lidar, IMU", "sensor": "lidar0", "level": True},
    "kiss_icp": {"label": "[KISS-ICP](https://github.com/PRBonn/kiss-icp) 1.3.0", "uses": "lidar", "sensor": "lidar0", "level": False},
    "genz_icp": {"label": "[GenZ-ICP](https://github.com/cocel-postech/genz-icp) 0.3.2", "uses": "lidar", "sensor": "lidar0", "level": False},
    "openvins": {"label": "[OpenVINS](https://github.com/rpng/open_vins) 2.7, told its speed at the start", "uses": "camera, IMU", "sensor": "cam0", "level": True},
    "openvins_alone": {"label": "OpenVINS 2.7, starting by itself", "uses": "camera, IMU", "sensor": "cam0", "level": True},
}
FLU = np.diag([1.0, -1.0, -1.0])  # Kestrel's axes point forward, right and down; these programs expect forward, left and up


def rotation(q):
    """From quaternions x, y, z, w, one per row."""
    x, y, z, w = np.moveaxis(np.asarray(q, float), -1, 0)
    return np.moveaxis(np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                                 [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                                 [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]), (0, 1), (-2, -1))


def quaternion(R):
    """x, y, z, w of one rotation matrix."""
    values, vectors = np.linalg.eigh(np.array([
        [R[0, 0] - R[1, 1] - R[2, 2], 0, 0, 0], [R[1, 0] + R[0, 1], R[1, 1] - R[0, 0] - R[2, 2], 0, 0],
        [R[2, 0] + R[0, 2], R[2, 1] + R[1, 2], R[2, 2] - R[0, 0] - R[1, 1], 0],
        [R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1], np.trace(R)]]) / 3.0)
    return vectors[:, np.argmax(values)]


# --- the recordings ---------------------------------------------------------------------------------------------------

def index(folder):
    return [(int(ns), folder / "data" / name) for ns, name in
            (line.split(",") for line in (folder / "data.csv").read_text().splitlines()[1:])]


def turns(recording):
    """Each lidar turn: the time of its end (ns), its points (forward, left, up) and when each was measured (ns)."""
    kind = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("time", "<f4"), ("ring", "<u2")])
    for ns, path in index(recording / "sensors/mav0/lidar0"):
        raw = path.read_bytes()
        points = np.frombuffer(raw[raw.index(b"DATA binary\n") + 12:], kind)
        if len(points) and np.ptp(points["time"]) > 0:  # the first turn of a flight is made in an instant
            yield ns, np.column_stack([points[c] for c in "xyz"]).astype(float) @ FLU, ns + np.round(points["time"] * 1e9).astype(np.int64)


# --- the programs: each takes a recording and gives (time in s, 4 x 4 pose of the airframe in a frame of its own) ------

def scan_matcher(odometry, recording, at=1.0):
    """`at`: the moment of a turn that the program gives its pose for, from 0 at its start to 1 at its end."""
    for ns, points, times in turns(recording):
        odometry.register_frame(points, (times - times.min()) / np.ptp(times))
        yield (ns - (1.0 - at) * np.ptp(times)) * 1e-9, np.array(odometry.last_pose)


def kiss_icp(recording):
    from kiss_icp.config.parser import load_config
    from kiss_icp.kiss_icp import KissICP

    yield from scan_matcher(KissICP(load_config(None)), recording)


def genz_icp(recording):
    from genz_icp.config.parser import load_config
    from genz_icp.genz_icp import GenZICP

    yield from scan_matcher(GenZICP(load_config(None)), recording, at=0.5)  # mid_pose_timestamp in its Deskew.cpp


def rko_lio(recording):
    from rko_lio.config import LIOConfig
    from rko_lio.lio import LIO

    odometry = LIO(LIOConfig())
    imu = np.loadtxt(recording / "sensors/mav0/imu0/data.csv", delimiter=",")
    fed = 0
    for ns, points, times in turns(recording):
        while fed < len(imu) and imu[fed, 0] <= ns:
            odometry.add_imu_measurement(FLU @ imu[fed, 4:7], FLU @ imu[fed, 1:4], int(imu[fed, 0]))
            fed += 1
        odometry.register_scan(points, times)
        yield ns * 1e-9, odometry.pose()


def openvins_alone(recording):
    yield from openvins(recording, told=False)


def openvins(recording, told=True):
    """Its own settings for the EuRoC recordings, with this drone's one camera and IMU, and three that depend on the flight:
    it may start in the air, for this drone never stands still; the motion in the picture that tells it whether it does is scaled
    to this lens; and it may use what is further away than 60 m, or it would see nothing at all from 120 m up."""
    import yaml

    home = Path(sys.prefix) / "openvins"
    about = {name: yaml.safe_load((recording / f"sensors/mav0/{name}/sensor.yaml").read_text()) for name in ("cam0", "imu0")}
    settings = (home / "config/estimator_config.yaml").read_text()
    for key, value in {"use_stereo": "false", "max_cameras": 1, "init_dyn_use": "true", "gravity_mag": 9.80665, "num_opencv_threads": 1,
                       "init_dyn_mle_max_threads": 1, "init_max_disparity": f"{10 * float(about['cam0']['intrinsics'][0]) / 458.654:.2f}", "verbosity": '"WARNING"'}.items():
        settings, n = re.subn(rf"(?m)^{key}:.*$", f"{key}: {value}", settings)
        if n != 1:
            raise ValueError(f"OpenVINS has no setting {key}")
    settings += "\nfi_max_dist: 1000.0\n"
    start = []
    if told:
        truth, begin = np.loadtxt(recording / "truth.tum"), FLIGHTS[recording.parent.name]["start"]
        i = int(np.argmin(np.abs(truth[:, 0] - begin)))
        speed = (truth[i + 1, 1:4] - truth[i - 1, 1:4]) / (truth[i + 1, 0] - truth[i - 1, 0])
        start = [" ".join(f"{v:.9g}" for v in (*truth[i], *speed))]
    imu = (home / "config/kalibr_imu_chain.yaml").read_text()
    for key in ("accelerometer_noise_density", "accelerometer_random_walk", "gyroscope_noise_density", "gyroscope_random_walk"):
        imu = re.sub(rf"(?m)^(  {key}:).*$", rf"\1 {about['imu0'][key]:.4e}", imu)
    camera = about["cam0"]
    mount = np.array(camera["T_BS"]["data"], float).reshape(4, 4).tolist()
    chain = "%YAML:1.0\n\ncam0:\n  T_imu_cam:\n" + "".join(f"    - {row}\n" for row in mount) + (
        f"  cam_overlaps: []\n  camera_model: pinhole\n  distortion_coeffs: {[float(c) for c in camera['distortion_coefficients']]}\n  distortion_model: radtan\n"
        f"  intrinsics: {[float(c) for c in camera['intrinsics']]}\n  resolution: {camera['resolution']}\n  rostopic: /cam0/image_raw\n")
    with tempfile.TemporaryDirectory() as folder:
        for name, text in (("estimator_config.yaml", settings), ("kalibr_imu_chain.yaml", imu), ("kalibr_imucam_chain.yaml", chain)):
            (Path(folder) / name).write_text(text)
        out = Path(folder) / "out.tum"
        done = subprocess.run([str(home / "openvins_run"), f"{folder}/estimator_config.yaml", str(recording / "sensors"), str(out), *start],
                              capture_output=True, text=True)
        for row in np.loadtxt(out, ndmin=2) if out.is_file() and out.stat().st_size else ():
            pose = np.eye(4)
            pose[:3, :3], pose[:3, 3] = rotation(row[4:8]), row[1:4]
            yield row[0], pose
        if done.returncode:
            raise RuntimeError((done.stderr or done.stdout)[-500:])


def fly(runs, seeds, flights):
    program = Path(os.environ.get("KESTREL_SIM", ROOT / "build/kestrel_sim"))
    for name in flights:
        flight = FLIGHTS[name]
        for seed in seeds:
            out = runs / name / str(seed)
            if (out / "truth.tum").is_file():
                continue
            command = [str(program), str(ROOT / f"scenarios/{flight['scenario']}.cfg"), "--seed", str(seed), "--sensors", "--out", str(out)]
            subprocess.run(command + [word for change in flight["set"] for word in ("--set", change)], check=True)


def run(runs, name):
    failed = False
    for flight, about in FLIGHTS.items():
        if about["sensor"] != PROGRAMS[name]["sensor"]:
            continue
        for recording in sorted(path.parent for path in (runs / flight).glob("*/sensors")):
            start, lines = time.perf_counter(), []
            try:
                for t, pose in globals()[name](recording):
                    world = FLU @ pose[:3, :3] @ FLU if PROGRAMS[name]["sensor"] == "lidar0" else pose[:3, :3]
                    place = FLU @ pose[:3, 3] if PROGRAMS[name]["sensor"] == "lidar0" else pose[:3, 3]
                    lines.append(" ".join(f"{v:.9g}" for v in (t, *place, *quaternion(world))))
            except Exception as error:  # what it managed until then still counts
                failed = failed or not lines
                print(f"{name} on {flight} {recording.name}: {type(error).__name__}: {error}", file=sys.stderr)
            seconds = time.perf_counter() - start
            (recording / f"{name}.tum").write_text("\n".join([f"# {seconds:.1f} s of computing", *lines]) + "\n")
            print(f"{name} {flight} {recording.name}: {len(lines)} poses in {seconds:.0f} s", flush=True)
    return failed


# --- the scores -------------------------------------------------------------------------------------------------------

def laid(path, truth, level, start):
    """The path moved so that it agrees with the true pose at the first time they share from `start` on."""
    path = path[path[:, 0] >= start - 1e-6]
    if not len(path):
        return path[:, :4]
    i = int(np.argmin(np.abs(truth[:, 0] - path[0, 0])))
    R = rotation(truth[i, 4:8]) @ rotation(path[0, 4:8]).T
    if level:
        yaw = math.atan2(R[1, 0] - R[0, 1], R[0, 0] + R[1, 1])
        R = np.array([[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]])
    return np.column_stack([path[:, 0], (path[:, 1:4] - path[0, 1:4]) @ R.T + truth[i, 1:4]])


def placed(own, truth, start):
    """Kestrel's own path, moved to the true place at `start` like the others. Its heading stays: north comes from its compass."""
    own = own[own[:, 0] >= start - 1e-6]
    i = int(np.argmin(np.abs(truth[:, 0] - own[0, 0])))
    return np.column_stack([own[:, 0], own[:, 1:4] - own[0, 1:4] + truth[i, 1:4]])


def once_a_second(path, start):
    """Rows of a path at whole seconds from `start`, between its first and last. More would only make the file long."""
    if len(path) < 2:
        return []
    t = np.arange(math.ceil(max(start, path[0, 0])), path[-1, 0] + 1e-6)
    gap = np.diff(path[:, 0])[np.clip(np.searchsorted(path[:, 0], t, side="left") - 1, 0, len(path) - 2)]
    t = t[gap < 1.0]  # it was lost in between
    return [[round(float(v), 3) for v in row] for row in np.column_stack([t, *(np.interp(t, path[:, 0], path[:, c]) for c in (1, 2, 3))])]


def collect(runs):
    results = []
    for name, flight in FLIGHTS.items():
        for recording in sorted(path.parent for path in (runs / name).glob("*/truth.tum")):
            truth = np.loadtxt(recording / "truth.tum")
            entry = {"flight": name, "seed": int(recording.name), "true": once_a_second(truth[:, :4], flight["start"]), "paths": {}, "computing_s": {}}
            with open(recording / "telemetry.csv", encoding="utf-8") as f:
                columns = f.readline().strip().split(",")
                own = np.loadtxt(f, delimiter=",", usecols=[columns.index(c) for c in ("t", "ex", "ey", "ez")])
            entry["paths"]["kestrel"] = once_a_second(placed(own, truth, flight["start"]), flight["start"])
            for program, about in PROGRAMS.items():
                file = recording / f"{program}.tum"
                if file.is_file():
                    text = file.read_text()
                    entry["computing_s"][program] = float(re.match(r"# ([\d.]+) s", text)[1])
                    path = np.loadtxt(file, ndmin=2) if text.count("\n") > 1 else np.empty((0, 8))
                    entry["paths"][program] = once_a_second(laid(path, truth, about["level"], flight["start"]), flight["start"])
            results.append(entry)
    return results


def score(entry, program):
    """How far off a path is, m, at every whole second that it has, and on what share of them it has a place at all."""
    true = {row[0]: np.array(row[1:]) for row in entry["true"]}
    path = [row for row in entry["paths"].get(program, []) if row[0] in true]
    points = np.array([true[t] for t in sorted(true)])
    length = float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())
    out = {"tracked": len(path) / len(true), "length_m": length, "rms_m": math.inf, "worst_m": math.inf, "end_m": math.inf}
    if len(path) >= 0.5 * len(true):  # or it was lost
        off = np.array([np.linalg.norm(true[row[0]] - row[1:]) for row in path])
        out |= {"rms_m": float(np.sqrt((off**2).mean())), "worst_m": float(off.max()), "end_m": float(off[-1])}
    return out


def tables(results):
    out = {}
    for name in FLIGHTS:
        flown = [entry for entry in results if entry["flight"] == name]
        if not flown:
            continue
        lines = ["| Program | Finds its way by | Off the true path, median of flights (m) | Worst flight (m) | At the end, median (m) | Had a position |",
                 "| --- | --- | ---: | ---: | ---: | ---: |"]
        rows = []
        for program, about in PROGRAMS.items():
            if not any(program in entry["paths"] for entry in flown):
                continue  # it did not run
            scores = [score(entry, program) for entry in flown]  # a flight without a path was flown all the same
            rms, end = ([s[key] for s in scores] for key in ("rms_m", "end_m"))
            uses = about["uses"].format({"lidar0": "lidar", "cam0": "camera"}[FLIGHTS[name]["sensor"]])
            shown = " | ".join(f"{v:.2f}" if math.isfinite(v) else "–" for v in (np.median(rms), max(rms), np.median(end)))
            rows.append((float(np.median(rms)), f"| {about['label']} | {uses} | {shown} | {100 * np.mean([s['tracked'] for s in scores]):.0f} % |"))
        length = np.median([score(entry, "kestrel")["length_m"] for entry in flown])
        out[name] = "\n".join([*lines, *(line for _, line in sorted(rows)), "", f"{len(flown)} flights of {length:.0f} m."])
    return out


def write_page(page, written):
    text = page.read_text(encoding="utf-8")
    for name, table in written.items():
        text, n = re.subn(rf"(<!-- scoreboard:{name} -->\n).*?(<!-- /scoreboard:{name} -->)", lambda m, table=table: m[1] + table + "\n" + m[2], text, flags=re.S)
        if n != 1:
            raise ValueError(f"{page} has no place for {name}")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("fly", "run", "score"))
    parser.add_argument("runs", nargs="?", type=Path)
    parser.add_argument("program", nargs="?", choices=[p for p in PROGRAMS if p != "kestrel"])
    parser.add_argument("--seeds", type=int, default=len(SEEDS))
    parser.add_argument("--flight", choices=FLIGHTS, help="fly only this one")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.command != "score" and args.runs is None or args.command == "run" and args.program is None:
        parser.error("say which folder, and for `run` which program")
    if args.command == "fly":
        fly(args.runs, range(1, args.seeds + 1), [args.flight] if args.flight else FLIGHTS)
    elif args.command == "run":
        return run(args.runs, args.program)
    elif args.runs:
        results = collect(args.runs)
        if args.out:
            args.out.write_text(json.dumps({"flights": results}, separators=(",", ":")) + "\n", encoding="utf-8")
        print("\n\n".join(tables(results).values()))
    else:
        PAGE.write_text(write_page(PAGE, tables(json.loads(RESULTS.read_text(encoding="utf-8"))["flights"])), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
