"""Score every simulator's trajectories by the same rules, and write the results page's tables.

    python benchmarks/score.py RUNS --out FILE      # score a folder of trajectories, print the scores and write the results file
    python benchmarks/score.py                      # score docs/results/simulators.json again and rewrite the tables in the pages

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
ORDER = ["Textbook", "Kestrel", "Kestrel-RotorPy", "Kestrel-simple", "RotorPy", "RotorPy-inflow", "Gazebo", "PX4-Gazebo", "ProjectAirSim"]
LABEL = {"Textbook": "Textbook equations", "Kestrel": "Kestrel", "Kestrel-RotorPy": "Kestrel, RotorPy's rotors", "Kestrel-simple": "Kestrel, simple rotors", "RotorPy": "RotorPy",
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
    # The path starts where the drone passes the first corner, not when it first comes near it: until then it is only joining.
    away = np.flatnonzero(near[started[0]:, 0] >= s["reached_m"])
    begin = started[0] + int(near[started[0]:, 0][:away[0] if len(away) else None].argmin())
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
            elif case == "install":
                numbers = {"version": flights[0]["version"], **dict(zip(flights[0]["columns"], flights[0]["rows"][0]))}
            elif case.startswith("survey") or case == "gps_loss":
                each = [survey(f, mission) for f in flights]
                done = [e for e in each if e["finished"]]
                planned = mission["gps_loss"]["seeds"] if case == "gps_loss" else len(each)  # a flight without a file did not finish
                numbers = {"flights": planned, "finished": len(done)}
                for key in (done[0] if done else {}):
                    if key != "finished":
                        numbers[key] = float(np.median([e[key] for e in done]))
                        if len(each) > 1:
                            numbers["worst_" + key] = float(max(e[key] for e in done))
                first = flights[0]
                if "wall_s" in first:
                    numbers["times_real_time"] = (first["rows"][-1][0] - first["rows"][0][0]) / first["wall_s"]
                elif "times_real_time" in first:
                    numbers["times_real_time"] = first["times_real_time"]
            else:
                numbers = physics(flights[0], by[case][REFERENCE][0], mission)
                if "Kestrel" in sims and sim not in (REFERENCE, "Kestrel"):
                    # Directly compare the two trajectories on their common time span.
                    a, b = table(sims["Kestrel"][0]), table(flights[0])
                    if any(np.any(np.diff(c["t"]) <= 0) for c in (a, b)):
                        raise ValueError("unordered plant samples")
                    valid = (a["t"] >= b["t"][0]) & (a["t"] <= b["t"][-1])
                    if valid.sum() < 2:
                        raise ValueError("plant trajectories have no common interval")
                    gap = np.linalg.norm([a[k][valid] - np.interp(a["t"][valid], b["t"], b[k]) for k in "ned"], axis=0)
                    numbers.update(kestrel_rms_m=float(np.sqrt(np.mean(gap**2))), kestrel_peak_m=float(gap.max()))
            out[case][sim] = {k: round(v, 5) if isinstance(v, float) else v for k, v in numbers.items()}
    for v in mission["physics"]["climb"]["speeds"]:
        out.setdefault(f"climb_{v:g}", {})["wind_tunnel"] = {"rotor_share": round(climb_reference(mission, v), 5)}
    return out


def number(x, digits=2):
    if x is None:
        return "–"
    return f"{x:,.0f}" if abs(x) >= 100 else f"{x:.{digits}f}"


def grid(head, rows):
    return "\n".join(["| " + " | ".join(r) + " |" for r in (head, ["---"] + ["---:"] * (len(head) - 1), *rows)])


def tables(results):
    """Every table of the page, from the scores alone."""
    scores = results["scores"]
    flown = lambda case: [s for s in ORDER if s in scores.get(case, {}) and s != REFERENCE]  # noqa: E731
    get = lambda case, sim, key: scores.get(case, {}).get(sim, {}).get(key)  # noqa: E731
    out, plants = {}, flown("hover")
    names = {"hover": "Hover, 10 s", "climb_descent": "Climb and descent, 10 s", "speed_step": "Step to 5 m/s, 12 s", "figure_eight": "Figure eight, 60 s",
             "wind": "Holding still as a 5 m/s wind starts, 15 s"}
    out["physics"] = grid(["RMS distance from the textbook flight (m)", *(LABEL[s] for s in plants)],
                          [[label, *(number(get(case, s, "rms_m"), 3) for s in plants)] for case, label in names.items()])
    independent = [s for s in ("RotorPy", "RotorPy-inflow", "Gazebo", "ProjectAirSim")
                   if any(get(case, s, "kestrel_rms_m") is not None for case in names)]
    if independent:
        out["paired"] = grid(["RMS distance from Kestrel (m)", *(LABEL[s] for s in independent)],
                             [[label, *(number(get(case, s, "kestrel_rms_m"), 3) for s in independent)]
                              for case, label in names.items()])
    speeds = results["mission"]["physics"]["climb"]["speeds"]
    out["climb"] = grid(["Extra rotor speed to climb at", "Wind tunnel", *(LABEL[s] for s in plants)],
                        [[f"{v:g} m/s", *(f"{100 * (get(f'climb_{v:g}', s, 'rotor_share') - 1):.1f} %".replace("-0.0", "0.0") for s in ("wind_tunnel", *plants))] for v in speeds])
    out["survey"] = grid(["Survey of 570 m at 5 m/s", "Off the path, RMS (m)", "Off the path, worst (m)", "Time (s)", "Top speed (m/s)", "Energy (Wh)"],
                         [[LABEL[s], *(number(get("survey", s, k), d) for k, d in (("rms_m", 2), ("max_m", 2), ("seconds", 1), ("top_m_s", 1), ("energy_wh", 1)))]
                          for s in flown("survey")])
    out["gps_loss"] = grid(["GPS lost after the first lane", "Finished", "Off the path, RMS (m)", "Off the path, worst (m)", "Off the last corner (m)"],
                           [[LABEL[s], f"{get('gps_loss', s, 'finished')} of {get('gps_loss', s, 'flights')}",
                             *(f"{number(get('gps_loss', s, k))} (worst flight {number(get('gps_loss', s, 'worst_' + k))})" for k in ("rms_m", "max_m", "final_m"))]
                            for s in flown("gps_loss")])
    full = {s: get("survey_fast", s, "times_real_time") or get("survey", s, "times_real_time") for s in ORDER}
    out["speed"] = grid(["Times real time", "Physics alone", "A whole survey with its autopilot"],
                        [[LABEL[s], number(get("speed", s, "times_real_time"), 1), number(full[s], 1)] for s in ORDER if get("speed", s, "times_real_time") or full[s]])
    out["install"] = grid(["Installing on Ubuntu 24.04", "Version", "Minutes", "On disk (MB)"],
                          [[LABEL[s], str(get("install", s, "version")), number(get("install", s, "seconds") / 60, 1), number(get("install", s, "disk_mb"), 0)] for s in flown("install")])
    pairs = [("Kestrel", "Kestrel"), ("Kestrel-RotorPy", "Kestrel-RotorPy"), ("Gazebo", "PX4-Gazebo"), ("RotorPy", "RotorPy"), ("ProjectAirSim", "ProjectAirSim")]  # physics, autopilot
    readme_labels = {**LABEL, "Kestrel": "Kestrel Autonomy", "Kestrel-RotorPy": "Kestrel Autonomy with RotorPy rotors"}
    tunnel, percent = get("climb_4", "wind_tunnel", "rotor_share"), lambda x: "–" if x is None else f"{100 * (x - 1):.1f} %".replace("-0.0", "0.0")
    out["readme"] = grid(["", "Speed step, off the textbook (m)", f"Extra rotor speed to climb at 4 m/s (wind tunnel: {percent(tunnel)})", "Survey, off the path (m)",
                          "GPS lost, off the last corner (m)", "Physics, times real time"],
                         [[readme_labels[flyer], number(get("speed_step", plant, "rms_m"), 3), percent(get("climb_4", plant, "rotor_share")), number(get("survey", flyer, "rms_m")),
                           number(get("gps_loss", flyer, "final_m")), number(get("speed", plant, "times_real_time"), 1)] for plant, flyer in pairs])
    out["machine"] = f"{results['machine']}, {results['date']}, [run {results['run']}]({results['run_url']})."
    return out


def pages(results):
    """The pages that show the tables, as they should read: each table stands between its own pair of markers."""
    made, out = tables(results), {}
    for page in (PAGE, HERE.parent / "README.md"):
        text = page.read_text(encoding="utf-8")
        for name, content in made.items():
            begin, end = f"<!-- benchmark:{name} -->", f"<!-- /benchmark:{name} -->"
            if begin in text:
                before, rest = text.split(begin)
                text = before + begin + "\n" + content + "\n" + end + rest.split(end)[1]
        out[page] = text
    return out


def load(folder):
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).rglob("*.json")) if p.name != RESULTS.name]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", type=Path, nargs="?", help="folder of trajectories; without it, the published ones are scored again and the pages rewritten")
    parser.add_argument("--out", type=Path, help="where to write the results file")
    args = parser.parse_args()
    if args.runs:
        mission = json.loads((HERE / "mission.json").read_text(encoding="utf-8"))
        files = load(args.runs)
        results = {"mission": mission, **next((f["about"] for f in files if "about" in f), {}), "runs": [f for f in files if "about" not in f]}
    else:
        results = json.loads(RESULTS.read_text(encoding="utf-8"))
    results["scores"] = score(results["runs"], results["mission"])
    for case, sims in results["scores"].items():
        for sim in sorted(sims, key=lambda s: ORDER.index(s) if s in ORDER else -1):
            print(f"{case:14} {sim:16}", sims[sim])
    if args.out:
        args.out.write_text(json.dumps(results, separators=(",", ":")).replace('{"simulator"', '\n{"simulator"') + "\n", encoding="utf-8", newline="\n")
    elif not args.runs:
        for page, text in pages(results).items():
            page.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
