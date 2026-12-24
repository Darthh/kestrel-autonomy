"""Emergencies over downtown San Diego, the hills of La Jolla and open hills, flown with safe_landing off and on.

    python tools/landing_study.py --seeds 40

Each seed is one emergency at a random moment of a survey: the battery at 6 %, a stuck gyro or a dead rotor on a
hexacopter. The battery also fails without GPS and in a strong wind. Both ways fly the same seed, so they are over the same ground when it happens. What the drone
came down on is taken from the truth. It needs the kestrel_py module for the city's data.
"""
import argparse
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from kestrel_tools import runner  # noqa: E402
from kestrel_tools.city import City  # noqa: E402

CELL = 5.0       # m, the grid that water, roads and footpaths are put on
AFTER = 120.0    # s a flight goes on after the emergency; a landing from 60 m takes about 50 s
STEEP = 10.0     # degrees
PLACES = {"downtown": ("san-diego", (100, 0, 700, 600)), "la-jolla": ("la-jolla", (100, 200, 700, 800)), "hills": None}


def ground_cover(city, area):
    """The scenario line for water, and the streets and footpaths that the city's traffic uses."""
    s, w, n, e = min(area[0], 0) - 300, min(area[1], 0) - 300, max(area[2], 0) + 300, max(area[3], 0) + 300
    north, east = np.meshgrid(np.arange(s, n, CELL) + CELL / 2, np.arange(w, e, CELL) + CELL / 2, indexing="ij")
    kind = np.where(city.is_water(east + city.east, north + city.north), 3, 0)
    for walking, _, _, points, _ in city.loops:
        p = points[:, [1, 0]] - (city.north, city.east)
        for a, b in zip(p, np.roll(p, -1, axis=0)):
            along = np.linspace(a, b, max(2, int(np.hypot(*(b - a)) / 2)))
            i, j = ((along - (s, w)) / CELL).astype(int).T
            for di in range(2):  # a street is about 10 m wide
                for dj in range(2):
                    ok = (i + di >= 0) & (j + dj >= 0) & (i + di < kind.shape[0]) & (j + dj < kind.shape[1])
                    at = (i[ok] + di, j[ok] + dj)
                    kind[at] = np.maximum(kind[at], 2 if walking else 1)
    boxes, growing = [], {}
    for i, row in enumerate(np.vstack([kind, np.zeros_like(kind[:1])])):
        edges = np.flatnonzero(np.diff(np.concatenate([[0], row, [0]])))
        runs = {(a, b, row[a]) for a, b in zip(edges[:-1], edges[1:]) if row[a]}
        for run in [r for r in growing if r not in runs]:
            boxes.append((run, growing.pop(run), i))
        for run in runs:
            growing.setdefault(run, i)
    names = ("", "road", "people", "water")
    return "ground_cover = " + ", ".join(f"{names[k]} {s + CELL * i0:g} {w + CELL * a:g} {s + CELL * i1:g} {w + CELL * b:g}"
                                         for (a, b, k), i0, i1 in boxes) + "\n"


def write_place(name, folder):
    lines = f"name = {name}\ncontingency = external\nbattery_reserve = 7\nfence_radius = 1200\n"
    if PLACES[name] is None:
        lines += "terrain_amplitude = 15\nterrain_follow = 1\nsurvey = 100 -300 700 300\n"
    else:
        site, area = PLACES[name]
        city = City(site)
        lines += "altitude = 60\nterrain_follow = 1\n" + city.scenario(area) + ground_cover(city, area)
    (folder / f"{name}.cfg").write_text(lines)


def emergency(cause, seed):
    """Overrides for one emergency, and when it can start at the earliest."""
    rng = np.random.default_rng([seed, 5])
    at = rng.uniform(40, 650)
    if cause.startswith("battery"):
        more = ["gps_outages=30-9000"] if cause == "battery, no GPS" else ["wind_speed=12", "wind_gust=2"] if cause == "battery, 12 m/s wind" else []
        return [f"battery_start={6 + 0.13 * at:.2f}", f"duration={1.3 * at + AFTER:.0f}", *more]
    fault = f"gyro_stuck={at:.1f}-900" if cause == "imu" else f"motor_failures={seed % 6}@{at:.1f}"
    return [fault, f"duration={at + AFTER:.1f}"] + (["rotor_model=1", "rotors=6"] if cause == "rotor" else [])


def fly(job, folder):
    place, cause, seed, on = job
    out = folder / f"{place}-{cause.replace(',', '').replace('/', ' ')}-{seed}-{on}"
    args = [str(runner.find_sim()), str(folder / f"{place}.cfg"), "--seed", str(seed), "--out", str(out)]
    for item in [*emergency(cause, seed), f"safe_landing={on}"]:
        args += ["--set", item]
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr)
    summary = json.loads((out / "summary.json").read_text())
    with open(out / "events.csv", newline="") as f:
        events = {row["kind"]: row for row in csv.DictReader(f)}
    with open(out / "telemetry.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    start = float(events["emergency"]["t"]) if "emergency" in events else math.nan
    since = next((r for r in rows if float(r["t"]) >= start), rows[-1])
    return {"place": place, "cause": cause, "seed": seed, "on": on, "start": start, "down": summary.get("came_down"), "outcome": summary["outcome"],
            "seconds": summary["end_time"] - start, "battery": float(rows[-1]["battery"]),
            "moved": math.hypot(float(rows[-1]["px"]) - float(since["px"]), float(rows[-1]["py"]) - float(since["py"])),
            "off": math.hypot(float(rows[-1]["px"]) - float(rows[-1]["ex"]), float(rows[-1]["py"]) - float(rows[-1]["ey"])),
            "chose": next((k for k in ("divert", "land_in_place") if k in events), None), "why": events.get("land_in_place", {}).get("detail", ""),
            "stopped": "divert_stopped" in events, "overridden": "safety_override" in events}


def verdict(r):
    """What a flight came down on, the worst first."""
    if r["down"] is None or r["down"]["on"] == "building":
        return "building"  # hit one, or was held over a roof by the safety monitor until the time or the battery was gone
    if r["battery"] <= 0.0:
        return "empty"
    if r["down"]["on"] == "water":
        return "water"
    if r["down"]["slope_deg"] > STEEP:
        return "steep"
    return r["down"]["on"]


ORDER = ["open", "road", "people", "steep", "water", "empty", "building"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--places", nargs="+", default=list(PLACES), choices=list(PLACES))
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--json", type=Path, help="write every flight here")
    args = ap.parse_args()
    causes = ("battery", "battery, no GPS", "battery, 12 m/s wind", "imu", "rotor")
    with tempfile.TemporaryDirectory(prefix="landing-") as tmp, ThreadPoolExecutor(args.workers) as pool:
        folder = Path(tmp)
        for place in args.places:
            write_place(place, folder)
        jobs = [(p, c, s, on) for p in args.places for c in causes for s in range(1, args.seeds + 1) for on in (0, 1)]
        flights = {(r["place"], r["cause"], r["seed"], r["on"]): r for r in pool.map(lambda j: fly(j, folder), jobs)}
    if args.json:
        args.json.write_text(json.dumps(list(flights.values()), indent=1))
    print("| Place | Failure | safe_landing | " + " | ".join(ORDER) + " | touchdown error, median (max) | s to the ground, median (max) |")
    print("| --- " * (len(ORDER) + 5) + "|")
    for p in args.places:
        for c in causes:
            for on in (0, 1):
                rs = [flights[p, c, s, on] for s in range(1, args.seeds + 1) if not math.isnan(flights[p, c, s, on]["start"])]
                got = [verdict(r) for r in rs]
                landed = [r for r in rs if r["down"] and r["down"]["on"] != "building"]
                spread = lambda key: f"{np.median([r[key] for r in landed]):.1f} ({max(r[key] for r in landed):.1f})" if landed else "-"
                print(f"| {p} | {c} | {'on' if on else 'off'} | " + " | ".join(str(got.count(k)) for k in ORDER) + f" | {spread('off')} | {spread('seconds')} |")
    worse = [(on, off) for (p, c, s, k), on in flights.items() if k for off in [flights[p, c, s, 0]]
             if not math.isnan(on["start"]) and ORDER.index(verdict(on)) > ORDER.index(verdict(off))]
    moved = [r for r in flights.values() if r["on"] and r["chose"] == "divert"]
    print(f"\n{len(moved)} of {sum(1 for r in flights.values() if r['on'] and not math.isnan(r['start']))} emergencies diverted, "
          f"{sum(r['stopped'] for r in moved)} ran out of time on the way")
    print(f"{len(worse)} came down on something worse than straight down:")
    for on, off in worse:
        print(f"  {on['place']} {on['cause']} seed {on['seed']}: {verdict(off)} -> {verdict(on)} ({on['chose']}, {on['seconds']:.0f} s, {on['battery']:.1f} % left) {on['why']}")


if __name__ == "__main__":
    main()
