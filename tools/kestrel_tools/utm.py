"""Air traffic and UTM: the synthetic ADS-B sample, kestrel_utm runs and their expectations.

    python -m kestrel_tools.utm sample      # rewrite scenarios/traffic/mission_bay_adsb.csv
    python -m kestrel_tools.utm run utm_corridor --seed 3

The traffic file is OpenSky's state-vector layout (time, icao24, callsign, lat, lon,
geoaltitude, velocity, heading, vertrate), with time in seconds on the scenario's clock: to
replay a real OpenSky export, subtract its first time stamp. The sample is synthetic, so it
carries no licence terms: a medical helicopter crossing the survey area low, and a light
aircraft passing well above it.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
from pathlib import Path

from . import runner
from .runner import Check

SAMPLE = runner.SCENARIO_DIR / "traffic" / "mission_bay_adsb.csv"
ORIGIN = (32.7767, -117.2283)  # the scenarios' default utm_origin
COLUMNS = ["time", "icao24", "callsign", "lat", "lon", "geoaltitude", "velocity", "heading", "vertrate"]


def _geo(north: float, east: float) -> tuple[float, float]:
    r = 6378137.0
    return (ORIGIN[0] + math.degrees(north / r), ORIGIN[1] + math.degrees(east / (r * math.cos(math.radians(ORIGIN[0])))))


def synthetic_traffic() -> str:
    """Straight, level legs sampled every 5 s, as an ADS-B ground network would log them."""
    legs = [  # icao24, callsign, start (north, east), heading deg, speed m/s, height m, t0, t1
        ("a4b1c2", "LIFE12", (300.0, 3000.0), 270.0, 40.0, 90.0, 60.0, 210.0),
        ("a1f3e9", "N734CS", (-4000.0, 0.0), 0.0, 55.0, 350.0, 0.0, 145.0),
    ]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(COLUMNS)
    rows = []
    for icao, call, (n0, e0), hdg, speed, height, t0, t1 in legs:
        t = t0
        while t <= t1 + 1e-9:
            d = speed * (t - t0)
            lat, lon = _geo(n0 + d * math.cos(math.radians(hdg)), e0 + d * math.sin(math.radians(hdg)))
            rows.append((t, icao, call, f"{lat:.6f}", f"{lon:.6f}", f"{height:.1f}", f"{speed:.1f}", f"{hdg:.1f}", "0.0"))
            t += 5.0
    for row in sorted(rows):
        w.writerow([f"{row[0]:.0f}", *row[1:]])
    return out.getvalue()


def utm_names() -> list[str]:
    return sorted(p.stem for p in runner.SCENARIO_DIR.glob("*.cfg") if "utm_flights" in runner.scenario_config(p.stem))


def run(scenario: str, seed: int, out_root: Path, overrides: tuple[str, ...] = ()) -> dict:
    """One kestrel_utm run: utm.json plus the scenario's config, and the Remote ID rows."""
    out = Path(out_root) / runner.scenario_path(scenario).stem / str(seed)
    cmd = [str(runner.find_sim("kestrel_utm")), str(runner.scenario_path(scenario)), "--seed", str(seed), "--out", str(out)]
    for o in overrides:
        cmd += ["--set", o]
    runner._execute(cmd, scenario, seed)
    data = json.loads((out / "utm.json").read_text(encoding="utf-8"))
    with open(out / "remote_id.csv", newline="", encoding="utf-8") as f:
        data["remote_id"] = list(csv.DictReader(f))
    data["config"] = runner.scenario_config(scenario, overrides)
    return data


def metrics(data: dict) -> dict:
    flights = data["flights"]
    return {
        "min_separation": data["min_separation"],
        "traffic_miss": data["traffic_miss"],
        "completed": sum(f["outcome"] == "completed" for f in flights) / len(flights),
        "changed": sum(f["changed"] for f in flights),
    }


UTM_RULES = {
    "utm_separation_min": ("Closest two flights came (m)", "min_separation"),
    "traffic_miss_min": ("Closest a drone came to manned traffic (m)", "traffic_miss"),
    "utm_completed_min": ("Share of flights completed", "completed"),
    "utm_changed_min": ("Flights delayed or re-altituded", "changed"),
}


def evaluate(data: dict, m: dict | None = None) -> list[Check]:
    """Checks a kestrel_utm run against its scenario's expect_ lines (all are minimums)."""
    m = m if m is not None else metrics(data)
    checks = []
    for key, raw in data["config"].items():
        if not key.startswith("expect_"):
            continue
        rule = key.removeprefix("expect_")
        if rule not in UTM_RULES:
            raise KeyError(f"{data['scenario']}.cfg: unknown UTM expectation '{key}'")
        label, metric = UTM_RULES[rule]
        actual = m[metric]  # None: never happened (no pair airborne together), which passes a minimum
        passed = actual is None or actual >= float(raw)
        checks.append(Check(rule, label, passed, actual if actual is not None else "never", ">= " + raw))
    return checks


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sample", help="rewrite the synthetic ADS-B sample")
    r = sub.add_parser("run", help="fly a UTM scenario and check its expectations")
    r.add_argument("scenario")
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--out", type=Path, default=runner.ROOT / "runs" / "utm")
    args = ap.parse_args(argv)
    if args.cmd == "sample":
        SAMPLE.parent.mkdir(parents=True, exist_ok=True)
        SAMPLE.write_text(synthetic_traffic(), encoding="utf-8", newline="\n")
        print("wrote", SAMPLE)
        return 0
    data = run(args.scenario, args.seed, args.out)
    for f in data["flights"]:
        print(f"  {f['uas_id']}: {f['outcome']}, altitude {f['filed_altitude']:.0f} -> {f['altitude']:.0f} m,"
              f" take-off {f['filed_takeoff']:.0f} -> {f['takeoff']:.0f} s, {f['conflicts']} conflicts filed")
    checks = evaluate(data)
    for c in checks:
        print(" ", c)
    return 0 if all(c.passed for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
