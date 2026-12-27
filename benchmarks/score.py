"""Score every simulator's trajectories by the same rules, and write the results page's tables.

    python benchmarks/score.py RUNS                 # print the tables
    python benchmarks/score.py RUNS --publish       # also write docs/results/simulators.json and docs/BENCHMARKS.md

It reads only trajectories, in one format, and knows nothing of who flew them. The rows it scores are the rows it publishes, so
anyone can score docs/results/simulators.json again: tools/tests/test_simulator_benchmarks.py does.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RESULTS, PAGE = HERE.parent / "docs/results/simulators.json", HERE.parent / "docs/BENCHMARKS.md"
REFERENCE = "Textbook"
ORDER = ["Textbook", "Kestrel", "Kestrel-simple", "RotorPy", "RotorPy-inflow", "Gazebo", "PX4-Gazebo", "ProjectAirSim"]
LABEL = {"Textbook": "Textbook equations", "Kestrel": "Kestrel", "Kestrel-simple": "Kestrel, simple rotors", "RotorPy": "RotorPy",
         "RotorPy-inflow": "RotorPy, with inflow", "Gazebo": "Gazebo", "PX4-Gazebo": "PX4 with Gazebo", "ProjectAirSim": "Project AirSim"}


def table(run):
    rows = np.array(run["rows"], float)
    return {name: rows[:, i] for i, name in enumerate(run["columns"])}


def off_path(points, corners):
    """Distance from each point to the nearest leg of the path."""
    a, b = corners[:-1], corners[1:]
    leg = b - a
    u = np.clip(((points[:, None] - a) * leg).sum(2) / (leg * leg).sum(1), 0.0, 1.0)
    return np.linalg.norm(points[:, None] - a - u[..., None] * leg, axis=2).min(1)


def climb_reference(mission, speed):
    """Rotor speed over hover speed that the wind tunnel's propeller needs to hold the airframe up in a steady climb."""
    air, tunnel = mission["airframe"], mission["propeller_wind_tunnel"]
    diameter, thrust = air["rotor_diameter_m"], air["mass_kg"] * mission["gravity"] / 4

    def lift(n):
        return 1.225 * np.interp(speed / (n * diameter), tunnel["advance_ratio"], tunnel["thrust_coefficient"]) * n * n * diameter**4
    hover = math.sqrt(thrust / (1.225 * tunnel["thrust_coefficient"][0] * diameter**4))
    low, high = hover, 2 * hover
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if lift(middle) < thrust else (low, middle)
    return low / hover


def physics(run, reference, mission):
    c, r = table(run), table(reference)
    gap = np.linalg.norm([c[k] - r[k] for k in "ned"], axis=0)
    late = c["t"] > c["t"][-1] - 3.0
    hover = math.sqrt(mission["airframe"]["mass_kg"] * mission["gravity"] / 4 / mission["airframe"]["thrust_n_per_rad2"])
    tilt = np.degrees(np.arccos(np.clip(1 - 2 * (c["qx"]**2 + c["qy"]**2), -1, 1)))
    return {"rms_m": float(np.sqrt((gap**2).mean())), "max_m": float(gap.max()), "tilt_deg": float(tilt[late].mean()),
            "rotor_share": float(np.mean([c[f"r{i}"][late].mean() for i in (1, 2, 3, 4)]) / hover)}


def survey(run, mission):
    """From the first corner to the last: how far off the lines, how long, how much energy."""
    s, c = mission["survey"], table(run)
    corners = np.array([[n, e, -s["height_m"]] for n, e in s["waypoints"]], float)
    p = np.column_stack([c["n"], c["e"], c["d"]])
    near = np.linalg.norm(p[:, None] - corners, axis=2)
    started = np.flatnonzero(near[:, 0] < s["reached_m"])
    if not len(started):
        return {"finished": False}
    begin = started[0]
    lost_at = run.get("gps_lost_s")
    if lost_at is None:
        ends = np.flatnonzero(near[:, -1] < s["reached_m"])
        if not len(ends):
            return {"finished": False}
        end = ends[0]
    else:  # judged where the autopilot itself says it has arrived
        ends = np.flatnonzero(c["t"] >= run["done_s"]) if run.get("done_s") else []
        if not len(ends):
            return {"finished": False}
        begin, end = np.flatnonzero(c["t"] >= lost_at)[0], ends[0]
    window = slice(begin, end + 1)
    miss = off_path(p[window], corners)
    out = {"finished": True, "rms_m": float(np.sqrt((miss**2).mean())), "max_m": float(miss.max()), "seconds": float(c["t"][end] - c["t"][begin]),
           "top_m_s": float((np.linalg.norm(np.diff(p[window], axis=0), axis=1) / np.diff(c["t"][window])).max())}
    if "wh" in c:
        out["energy_wh"] = float(c["wh"][end] - c["wh"][begin])
    if lost_at is None:
        out["worst_corner_m"] = float(near[window].min(0).max())
    else:
        held = (c["t"] >= run["done_s"] + 5) & (c["t"] <= run["done_s"] + 10)  # hovering at what it takes for the last corner
        out["final_m"] = float(np.linalg.norm(p[held, :2] - corners[-1, :2], axis=1).mean())
    return out


def score(runs, mission):
    """{case: {simulator: numbers}}; several flights of one case become a median and a worst."""
    by = {}
    for run in runs:
        by.setdefault(run["case"].split("-seed")[0], {}).setdefault(run["simulator"], []).append(run)
    out = {}
    for case, sims in by.items():
        out[case] = {}
        for sim, flights in sims.items():
            if case == "speed":
                sim_s, wall_s = np.sum([f["rows"][0] for f in flights], axis=0)
                numbers = {"times_real_time": float(sim_s / wall_s)}
            elif case.startswith("survey") or case == "gps_loss":
                each = [survey(f, mission) for f in flights]
                done = [e for e in each if e["finished"]]
                numbers = {"flights": len(each), "finished": len(done)}
                for key in (done[0] if done else {}):
                    if key != "finished":
                        numbers[key], numbers["worst_" + key] = float(np.median([e[key] for e in done])), float(max(e[key] for e in done))
            else:
                numbers = physics(flights[0], sims_reference(by, case), mission)
            out[case][sim] = {k: round(v, 5) if isinstance(v, float) else v for k, v in numbers.items()}
    for v in mission["physics"]["climb"]["speeds"]:
        out.setdefault(f"climb_{v:g}", {})["wind_tunnel"] = {"rotor_share": round(climb_reference(mission, v), 5)}
    return out


def sims_reference(by, case):
    return by[case][REFERENCE][0]


def load(folder):
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).glob("*.json"))]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    scores = score(load(args.runs), json.loads((HERE / "mission.json").read_text(encoding="utf-8")))
    for case, sims in scores.items():
        for sim in sorted(sims, key=lambda s: ORDER.index(s) if s in ORDER else -1):
            print(f"{case:14} {sim:16}", sims[sim])
