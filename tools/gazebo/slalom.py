"""Compare Kestrel and a Gazebo Sim 8 ideal force reference at fixed northings.

From the project root, generate the reference once with the Gazebo Harmonic
Python bindings, physics system and DART plugin installed (no GUI needed).
On Ubuntu Noble with the OSRF repository these are python3-gz-sim8,
python3-gz-math7, libgz-sim8-plugins and libgz-physics7-dartsim-dev.

    python3 tools/gazebo/slalom.py reference build/reference.csv
    build/kestrel_sim tools/gazebo/slalom.cfg --seed 1 --set imu_profile=rotors --out build/run
    python3 tools/gazebo/slalom.py compare build/reference.csv build/run

The two controllers have different speed profiles. Compare the first forward
crossing of each gate plane, never nearest times or the best of repeated visits.
The reference models a translating mass, with no rotor lag, sensing or contacts.
"""

import argparse
import csv
import json
import math
import tempfile
from pathlib import Path

DT = .005
MASS = 1.5
G = 9.80665
CONFIG = Path(__file__).with_name("slalom.cfg")


def course():
    settings = {}
    for line in CONFIG.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("#")[0].partition("=")
        if sep:
            settings[key.strip()] = value.strip()
    points = [tuple(map(float, s.split())) for s in settings["waypoints"].split(",")]
    return points, float(settings["altitude"]), float(settings["cruise_speed"])


def accelerations():
    points, height, speed = course()
    route = [(0, 0, 0), (0, 0, height), *points, (*points[-1][:2], 0)]
    for start, end in zip(route, route[1:]):
        # Derivative of a minimum-jerk segment, at rest at both ends.
        count = math.ceil(1.875 * math.dist(start, end) / (speed * DT))
        old = 0.
        for i in range(1, count + 1):
            s = i / count
            rate = 30 * (s * (1 - s))**2 / (count * DT)
            yield tuple((b - a) * (rate - old) / DT for a, b in zip(start, end))
            old = rate


def reference(path):
    from gz.math7 import Vector3d
    from gz.sim8 import Link, Model, TestFixture, World, world_entity

    sdf = f"""<sdf version="1.9"><world name="slalom">
      <physics name="dart" type="ignored"><max_step_size>{DT}</max_step_size>
        <real_time_factor>0</real_time_factor></physics>
      <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
      <gravity>0 0 -{G}</gravity>
      <model name="reference"><link name="body"><inertial><mass>{MASS}</mass></inertial>
      </link></model></world></sdf>"""
    commands = list(accelerations())
    poses = [(0., 0., 0., 0.)]
    link = None

    def pre(info, ecm):
        nonlocal link
        if link is None:
            world = World(world_entity(ecm))
            model = Model(world.model_by_name(ecm, "reference"))
            link = Link(model.link_by_name(ecm, "body"))
        north, east, up = commands[len(poses) - 1]
        # Gazebo ENU versus Kestrel NED. Gravity acts separately in DART.
        link.add_world_force(ecm, Vector3d(MASS * east, MASS * north, MASS * (up + G)))

    def post(info, ecm):
        p = link.world_pose(ecm).pos()
        poses.append((info.sim_time.total_seconds(), p.y(), p.x(), p.z()))

    with tempfile.TemporaryDirectory() as folder:
        world_file = Path(folder) / "slalom.sdf"
        world_file.write_text(sdf, encoding="utf-8")
        fixture = TestFixture(str(world_file))
        fixture.on_pre_update(pre)
        fixture.on_post_update(post)
        fixture.finalize()
        if not fixture.server().run(True, len(commands), False) or len(poses) != len(commands) + 1:
            raise RuntimeError("incomplete Gazebo run")
    points, _, _ = course()
    if (not all(math.isfinite(v) for row in poses for v in row) or
            any(abs(row[0] - i * DT) > 1e-6 for i, row in enumerate(poses))):
        raise ValueError("invalid Gazebo samples or clock")
    if math.dist(poses[-1][1:], (*points[-1][:2], 0)) > .01:
        raise ValueError("Gazebo missed the expected end of the course")
    for gate in points[:-1]:
        if math.dist(crossing(poses, gate[0]), gate[1:]) > .01:
            raise ValueError("Gazebo missed a gate")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["t", "north", "east", "height"])
        writer.writerows(poses)
    print(f"Wrote {len(poses)} Gazebo samples to {path}")


def crossing(poses, north):
    for a, b in zip(poses, poses[1:]):
        if a[1] < north <= b[1]:
            f = (north - a[1]) / (b[1] - a[1])
            return tuple(a[j] + f * (b[j] - a[j]) for j in (2, 3))
    raise ValueError(f"missing forward crossing at {north:g} m")


def read_track(path, reference_track=False):
    with path.open(newline="", encoding="utf-8") as stream:
        rows = csv.DictReader(stream)
        if reference_track:
            track = [(float(r["t"]), float(r["north"]), float(r["east"]), float(r["height"])) for r in rows]
        else:
            track = [(float(r["t"]), float(r["px"]), float(r["py"]), -float(r["pz"])) for r in rows]
    if not track or not all(math.isfinite(v) for row in track for v in row):
        raise ValueError(f"{path} has missing or non-finite positions")
    if any(b[0] <= a[0] or b[0] - a[0] > .25 for a, b in zip(track, track[1:])):
        raise ValueError(f"{path} has invalid timestamps or gaps")
    return track


def compare(ref, run):
    points, _, _ = course()
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    if summary["scenario"] != "slalom" or summary["waypoints"] != [list(p[:2]) for p in points]:
        raise ValueError(f"{run} uses a different course")
    actual = read_track(run / "telemetry.csv")
    errors = []
    for n, e, h in points[:-1]:
        target = crossing(ref, n)
        if math.dist(target, (e, h)) > .01:
            raise ValueError("reference does not match the configured gates")
        errors.append(math.dist(crossing(actual, n), target))
    return dict(seed=summary["seed"], outcome=summary["outcome"], gate_errors_m=errors,
                gate_rms_m=math.sqrt(sum(x*x for x in errors) / len(errors)), max_m=max(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("reference").add_argument("csv", type=Path)
    check = actions.add_parser("compare")
    check.add_argument("csv", type=Path)
    check.add_argument("runs", nargs="+", type=Path)
    args = parser.parse_args()
    if args.action == "reference":
        reference(args.csv)
    else:
        ref = read_track(args.csv, True)
        for run in args.runs:
            print(json.dumps(compare(ref, run), allow_nan=False))


if __name__ == "__main__":
    main()
