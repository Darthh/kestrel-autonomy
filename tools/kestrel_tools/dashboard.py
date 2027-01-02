"""Run the Monte Carlo suite and build the static results dashboard.

    python -m kestrel_tools.dashboard --seeds 20 --out site

Several machines can share the flying: each runs one `--part K/N`, then `--merge` joins the
part-K.json files they wrote in --out and writes the same site.

Serve site/ over HTTP to use the station or open site/monte-carlo.html directly
to review results offline. No server-side application is required.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import groupby, product, zip_longest
from pathlib import Path

import numpy as np

from . import bundles, discovery, metrics, runner

WEB_DIR = runner.ROOT / "dashboard"
WINDOW_KEYS = {"gps": "gps_outages", "vo": "vo_outages", "link": "link_losses", "glitch": "gps_glitches"}
TRACE_EVENTS = {
    "takeoff_complete", "survey_complete", "rth", "emergency", "landed", "finished",
    "gps_lost", "gps_restored", "vo_lost", "vo_restored", "link_lost", "link_restored",
    "gps_rejected", "gps_accepted",
}


def _round(values, digits: int = 2) -> list:
    return [round(float(v), digits) for v in values]


def _segments(run: runner.Run) -> list:
    """Active behavior as [start, end, branch, leaf] blocks, from 'Root > Branch > Leaf' paths."""
    t, paths = run.col("t"), run.col("behavior")
    out, start = [], 0
    for i in range(1, len(t) + 1):
        if i < len(t) and paths[i] == paths[start]:
            continue
        parts = paths[start].split(" > ")
        if len(parts) >= 3:
            end = t[i] if i < len(t) else t[-1]
            out.append([round(float(t[start]), 1), round(float(end), 1), parts[1], parts[-1]])
        start = i
    return out


def _trace(run: runner.Run, step: int = 5) -> dict:
    """One run at 2 Hz for the explorer charts."""
    n = len(run.col("t"))
    idx = np.unique(np.r_[np.arange(0, n, step), n - 1])
    pick = lambda name: _round(run.col(name)[idx])  # noqa: E731
    return {
        "t": _round(run.col("t")[idx], 1),
        "tn": pick("px"), "te": pick("py"), "en": pick("ex"), "ee": pick("ey"),
        "err": _round(metrics.horizontal_error(run)[idx]),
        "sig3": _round(3.0 * metrics.horizontal_sigma(run)[idx]),
        "bvo_t": _round(run.col("tbvo_x")[idx], 3), "bvo_e": _round(run.col("bvo_x")[idx], 3),
        "battery": _round(run.col("battery")[idx], 1),
        "segments": _segments(run),
        "events": [e for e in run.events if e["kind"] in TRACE_EVENTS],
        "sar_targets": run.summary.get("sar_targets", []),
        "sar_tracks": run.summary.get("sar_tracks", []),
    }


def _tracks(runs: list[runner.Run]) -> dict:
    """Where every seed flew, once a second, for the 3D view (dashboard/live/runs.ts): decimetres north, east and up,
    and hundredths of a radian of heading. A file of its own per scenario, which only that view loads."""
    config = runs[0].config
    seeds = []
    for run in runs:
        pick = lambda name, scale: [round(float(v) * scale) for v in run.col(name)[::10]]  # noqa: B023, E731
        seeds.append({"seed": run.seed, "passed": all(c.passed for c in run.checks),
                      "n": pick("px", 10), "e": pick("py", 10), "u": pick("pz", -10), "yaw": pick("yaw", 100),
                      **({"wing": pick("wing", 1)} if run.col("wing").any() else {})})
    return {"airframe": config.get("airframe", "multirotor"), "rotors": int(config.get("rotors", 4)),
            "ship": [float(config.get(f"ship_{key}", usual)) for key, usual in (("speed", 5), ("heading", 90), ("turn_rate", 0))] if config.get("ship", "0") == "1" else None,
            "buildings": config.get("buildings", ""), "seeds": seeds}


def _scenario(name: str, runs: list[runner.Run], traces: int) -> dict:
    per_seed, check_rows = [], {}
    for run in runs:
        m, checks = run.metrics, run.checks
        per_seed.append({
            "seed": run.seed, "passed": all(c.passed for c in checks), "outcome": m["outcome"],
            "rmse_h": m["rmse_h"], "max_err": m["max_err"], "landing_error": m["landing_error"],
            "rth_time": m["rth_time"], "min_battery": m["min_battery"],
            "max_err_denied": m["max_err_denied"], "max_range": m["max_range"],
            "rth_after_link_loss": m["rth_after_link_loss"], "end_time": m["end_time"],
            "failed": [str(c) for c in checks if not c.passed],
        })
        for c in checks:
            check_rows.setdefault(c.rule, []).append(c)

    ensemble = runs[0].ensemble
    ensemble_checks = ensemble["checks"]
    checks = []
    for results in check_rows.values():
        # The least margin can belong to a missing value or a failed text check.
        # Show that seed's own limit too, e.g. for a changing uncertainty bound.
        worst = min(results, key=lambda c: (c.passed, c.margin))
        checks.append({"label": worst.label, "limit": worst.limit, "passed": sum(bool(c.passed) for c in results),
                       "total": len(runs), "worst": worst.actual})
    for c in ensemble_checks:
        checks.append({"label": c.label, "limit": c.limit, "passed": int(c.passed), "total": 1, "worst": c.actual})

    n = min(len(r.col("t")) for r in runs)
    every = slice(0, n, 10)  # 1 Hz
    config = runs[0].config
    return {
        "name": name,
        "description": config.get("description", ""),
        "expected": config.get("expect_outcome", ""),
        "passed": sum(s["passed"] for s in per_seed),
        "total": len(runs),
        # None: the scenario declares no consistency check (the filter is fed lies on purpose).
        "ensemble_passed": all(c.passed for c in ensemble_checks) if ensemble_checks else None,
        "checks": checks,
        "per_seed": per_seed,
        "home": [float(v) for v in config.get("home", "0 0").split()],
        "fence_radius": float(runs[0].summary["fence_radius"]),
        "waypoints": runs[0].summary["waypoints"],
        "no_fly_zones": runs[0].summary.get("no_fly_zones", []),
        "windows": {key: runner.windows(config, cfg_key) for key, cfg_key in WINDOW_KEYS.items()},
        "ensemble": {
            "t": _round(runs[0].col("t")[every], 1),
            "err": [_round(metrics.horizontal_error(r)[every]) for r in runs],
            "sig3_median": _round(np.median([3.0 * metrics.horizontal_sigma(r)[every] for r in runs], axis=0)),
            "anees": _round(ensemble["anees"][::10]),
            "bounds": _round(ensemble["bounds"], 3),
            "inside": ensemble["inside"],
            "mean": ensemble["mean"],
        },
        "traces": {str(r.seed): _trace(r) for r in runs[:traces]},
        "tracks": _tracks(runs),
    }


def _commit() -> str:
    if sha := os.environ.get("GITHUB_SHA"):
        return sha[:7]
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=runner.ROOT, capture_output=True, text=True, check=False, timeout=120)
        return out.stdout.strip() or "local"
    except (OSError, subprocess.TimeoutExpired):
        return "local"


def _overview(scenarios: list[dict]) -> dict:
    by_name = {s["name"]: s for s in scenarios}

    def worst(name: str, key: str):
        values = [r[key] for r in by_name.get(name, {}).get("per_seed", [])]
        return max((v for v in values if v is not None), default=None)

    denied = by_name.get("gps_denied_survey", {}).get("windows", {}).get("gps", [])
    geofence = by_name.get("geofence")
    means = [s["ensemble"]["mean"] for s in scenarios if s["ensemble_passed"] is not None]
    return {
        "runs_passed": sum(s["passed"] for s in scenarios),
        "runs_total": sum(s["total"] for s in scenarios),
        "ensemble_checked": sum(s["ensemble_passed"] is not None for s in scenarios),
        "ensemble_passed": sum(s["ensemble_passed"] is True for s in scenarios),
        "anees_mean": float(np.mean(means)) if means else None,
        "worst_denied_error": worst("gps_denied_survey", "max_err_denied"),
        "denied_seconds": sum(b - a for a, b in denied),
        "worst_link_reaction": worst("link_loss", "rth_after_link_loss"),
        "fence_margin": (geofence["fence_radius"] - worst("geofence", "max_range")) if geofence else None,
    }


FILTER_CASES = list(product(("gps_denied_survey", "gps_vo_loss"), ("eskf", "ieskf", "ukf", "iekf")))


def _filter_comparison(out_root: Path, seeds: int, share: slice) -> dict:
    """Compare all four filters on the two hardest navigation scenarios, plus filter cost."""
    rows = []
    for scenario, kind in FILTER_CASES[share]:
        runs = runner.run_many([scenario], range(1, seeds + 1), out_root / "filters" / kind,
                               overrides=(f"filter={kind}",), scores_only=True)
        ms, ens = [r.metrics for r in runs], runs[0].ensemble
        rows.append({"scenario": scenario, "filter": kind, "inside": ens["inside"], "anees": ens["mean"],
                     "rmse": float(np.mean([m["rmse_h"] for m in ms])), "worst": float(max(m["max_err"] for m in ms))})
    bench = []
    if not share.start:  # Only the first part supplies the timings.
        try:
            exe = runner.find_sim("kestrel_bench")
        except FileNotFoundError:
            pass  # Coverage and sanitizer builds omit the allocation counter.
        else:
            bench = json.loads(subprocess.check_output([str(exe), "--json"], timeout=120))
    return {"seeds": seeds, "rows": rows, "bench": bench}


def _sweep(seeds: int) -> dict:
    """Worst drift without GPS against outage length and visual-odometry bias."""
    lengths = [60, 120, 180, 240]
    biases = [0.05, 0.10, 0.15, 0.25, 0.35]
    points = [(length, bias) for length in lengths for bias in biases for _ in range(seeds)]
    flights = runner.fly([("gps_denied_survey", 1 + i % seeds, (f"gps_outages=40-{40 + length}", f"vo_bias_sigma={bias}"), ())
                          for i, (length, bias) in enumerate(points)])
    cells = {}
    for point, flight in zip(points, flights):
        cells.setdefault(point, []).append(flight.metrics["max_err_denied"])
    return {"seeds": seeds, "lengths": lengths, "biases": biases,
            "worst": [[round(max(cells[(length, bias)]), 2) for bias in biases] for length in lengths]}


def _swarm(out_root: Path, seeds: int, share: slice) -> list[dict]:
    out = []
    for name in runner.swarm_names()[share]:
        with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
            runs = list(pool.map(lambda seed: runner.run_swarm(name, seed, out_root / "swarm"), range(1, seeds + 1)))
        ms = [r["metrics"] for r in runs]
        failures = [f"seed {r['seed']}: {check}" for r in runs for check in r["checks"] if not check.passed]
        first = runs[0]
        out.append({
            "failures": failures,
            "name": name, "description": first["config"].get("description", ""), "seeds": seeds,
            "lanes_completed_min": min((m["lanes_completed"] for m in ms if m["lanes_completed"] is not None), default=None),  # a formation has no lanes
            "duplicates_max": max(m["duplicate_lanes"] for m in ms),
            "reassigned": [m["reassigned"] for m in ms],
            "coverage_time": [m["coverage_time"] for m in ms],
            "completed_min": min(m["agents_completed"] for m in ms),
            "min_separation": min(m["min_separation"] for m in ms),
            "max_nav_error": max(m["max_nav_error"] for m in ms),
            "range_fusions": float(np.mean([m["range_fusions"] for m in ms])),
            "custody": float(np.mean([m["custody"] for m in ms])) if ms[0]["custody"] is not None else None,
            "example": {"lanes": first["lanes"], "lane_done_by": first["lane_done_by"], "lane_done_at": first["lane_done_at"],
                        "agents": [{"id": a["id"], "failed_at": a["failed_at"], "outcome": a["outcome"],
                                    "track": [[round(p[0], 1), round(p[1], 1), round(p[2], 1)] for p in a["track"][::2]]}
                                   for a in first["agent_runs"]],
                        "events": [e for e in first["events"] if e["kind"] != "lane_lost"]},
        })
    return out


def build(runs: Iterable[runner.Run], seeds: int, traces: int, seconds: float) -> dict:
    """Reduce one scenario at a time so only its seeds need raw telemetry in memory."""
    if isinstance(runs, list):  # also accept unordered runs supplied by callers
        runs = sorted(runs, key=lambda r: r.scenario)
    scenarios = [_scenario(name, sorted(group, key=lambda r: r.seed), traces)
                 for name, group in groupby(runs, key=lambda r: r.scenario)]
    return _report(scenarios, seeds, seconds)


def _report(scenarios: list[dict], seeds: int, seconds: float, commit: str | None = None) -> dict:
    per_seed = [r for s in scenarios for r in s["per_seed"]]
    return {
        "meta": {
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "commit": commit if commit is not None else _commit(),
            "seeds": seeds,
            "runs": len(per_seed),
            "wall_seconds": round(seconds, 1),
            "simulated_minutes": round(sum(r["end_time"] for r in per_seed) / 60.0),
        },
        "overview": _overview(scenarios),
        "scenarios": scenarios,
    }


def extras(out_root: Path, seeds: int, share: slice = slice(None)) -> dict:
    """The studies beyond the per-scenario Monte Carlo: filters, sensitivity, swarm, real data."""
    real = runner.ROOT / "docs" / "results" / "euroc.json"
    learned = runner.ROOT / "docs" / "results" / "contingency.json"
    return {
        "contingency": json.loads(learned.read_text(encoding="utf-8")) if learned.exists() else None,
        "filters": _filter_comparison(out_root, max(3, seeds // 2), share),
        "sweep": None if share.start else _sweep(3),  # short: the first part flies all of it
        "swarm": _swarm(out_root, max(3, seeds // 4), share),
        "real_data": json.loads(real.read_text(encoding="utf-8")) if real.exists() else None,
    }


def merge(folder: Path) -> dict:
    """The whole suite's data from its parts, in the order one machine would have flown it."""
    parts = sorted((json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("part-*.json")), key=lambda d: d["part"])
    found = [d["part"] for d in parts]
    if not parts or found != [[k, found[0][1]] for k in range(1, found[0][1] + 1)]:
        raise SystemExit(f"{folder} needs every part of one run, found {['/'.join(map(str, p)) for p in found]}")

    first = parts[0]
    commit, seeds = first["meta"]["commit"], first["meta"]["seeds"]
    names, swarms = runner.scenario_names(), runner.swarm_names()
    for i, part in enumerate(parts):
        share = slice(i, None, len(parts))
        if (part["meta"]["commit"] != commit or part["meta"]["seeds"] != seeds or
                part["filters"]["seeds"] != max(3, seeds // 2) or
                any(s["seeds"] != max(3, seeds // 4) for s in part["swarm"])):
            raise SystemExit(f"Part {i + 1} does not match build {commit} with {seeds} seeds")
        if ([s["name"] for s in part["scenarios"]] != names[share] or
                [s["name"] for s in part["swarm"]] != swarms[share] or
                [(r["scenario"], r["filter"]) for r in part["filters"]["rows"]] != FILTER_CASES[share]):
            raise SystemExit(f"Part {i + 1} has missing, duplicate or unexpected scenarios")
        for s in part["scenarios"]:
            if s["total"] != seeds or [r["seed"] for r in s["per_seed"]] != list(range(1, seeds + 1)):
                raise SystemExit(f"Unexpected seeds for {s['name']} in part {i + 1}")

    def dealt(rows) -> list:
        return [row for hand in zip_longest(*map(rows, parts)) for row in hand if row is not None]

    return {
        **first,
        **_report(dealt(lambda d: d["scenarios"]), seeds, max(d["meta"]["wall_seconds"] for d in parts), commit),
        "filters": {**first["filters"], "rows": dealt(lambda d: d["filters"]["rows"])},
        "swarm": dealt(lambda d: d["swarm"]),
    }


# Scenarios offered in the live ground station, first one loaded by default. "sandbox" is an
# open three-drone search with nothing scripted, for drawing threats on.
LIVE_PRESETS = ["sandbox", "swarm_search", "swarm_contested", "swarm_dense", "swarm_formation", "swarm_relief", "track_vehicles", "ew_transit",
                "gps_spoof", "no_fly_popup", "tailsitter_survey", "sea_search", "ship_recovery"]
SANDBOX = """name = sandbox
description = Three drones survey an open area. Nothing is scripted: draw the threats yourself.
agents = 3
comm_drop = 0.2
comm_range = 1500
survey = 100 -300 600 300
survey_spacing = 100
fence_radius = 1200
duration = 900
"""


def _announce_modules(page: Path) -> None:
    """Name every module that a page's scripts import in its head. The browser then fetches them together, and not one
    after the other as it reads who imports whom."""
    html = page.read_text(encoding="utf-8")
    found: dict[str, None] = {}
    waiting = [(page.parent / src).resolve() for src in re.findall(r'<script type="module" src="([^"]+)"', html)]
    while waiting:
        script = waiting.pop(0)
        name = os.path.relpath(script, page.parent.resolve()).replace(os.sep, "/")
        if name in found or not script.exists():
            continue
        found[name] = None
        waiting += [(script.parent / name).resolve() for name in re.findall(r'^(?:import|export)\b[^;"]*"(\.[^"]+)"', script.read_text(encoding="utf-8"), re.M)]
    links = "".join(f'    <link rel="modulepreload" href="{name}" />\n' for name in found)
    page.write_text(re.sub(r" *</head>", lambda end: links + end[0], html, count=1), encoding="utf-8", newline="\n")


def write_live(out: Path) -> bool:
    """The live ground station: page, presets and (if built) the WebAssembly module.
    Returns whether the module was found."""
    live = out / "live"
    live.mkdir(parents=True, exist_ok=True)
    for asset in WEB_DIR.iterdir():
        if asset.is_file() and asset.suffix != ".ts":
            shutil.copy(asset, out / asset.name)
    skipped = shutil.ignore_patterns("*.gray", "*.ts", "*.glsl", "*.glb", "aerial.webp", "SHA256SUMS")
    shutil.copytree(WEB_DIR / "live", live, dirs_exist_ok=True, ignore=lambda folder, names: skipped(folder, names) | bundles.loose(folder, names))  # build-web/ has each .glb as a .mesh; aerial.webp: for map matching; the pages show aerial.avif; SHA256SUMS: for installed kestrel_tools, which read their own copy
    bundles.write(WEB_DIR / "live/assets/beam", live / "assets/beam")
    # The pages' scripts are TypeScript, compiled by `npm run build` into build-web/.
    web_build = Path(os.environ.get("KESTREL_WEB_BUILD", runner.ROOT / "build-web"))
    if (web_build / "app.js").exists():
        shutil.copytree(web_build, out, dirs_exist_ok=True)
    else:
        print(f"warning: no compiled scripts in {web_build}; run `npm ci && npm run build` first", file=sys.stderr)
    for page in live.glob("*.html"):
        _announce_modules(page)
    presets = {}
    for name in LIVE_PRESETS:
        text = SANDBOX if name == "sandbox" else (runner.SCENARIO_DIR / f"{name}.cfg").read_text(encoding="utf-8")
        lines = [ln for ln in text.splitlines() if not ln.strip().startswith(("expect_", "#"))]
        desc = runner.scenario_config(name).get("description", "") if name != "sandbox" else "Draw the threats yourself."
        presets[name] = {"title": f"{name}: {desc}"[:90], "text": "\n".join(lines) + "\n"}
    revision = "window.KESTREL_BUILD = " + json.dumps(_commit()) + ";\n"
    (live / "presets.js").write_text(revision + "window.KESTREL_PRESETS = " + json.dumps(presets) + ";\n", encoding="utf-8")
    for report in ("validation.json", "recordings.json"):
        shutil.copy(runner.ROOT / "docs" / "results" / report, live / report)
    discovery.write_discovery(out)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        discovery.hosted_links(out)
    wasm_dir = Path(os.environ.get("KESTREL_WASM_DIR", runner.ROOT / "build-wasm"))
    found = (wasm_dir / "kestrel_live.wasm").exists()
    if found:
        for name in ("kestrel_live.js", "kestrel_live.wasm"):
            shutil.copy(wasm_dir / name, live / name)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Monte Carlo suite and build the dashboard.")
    parser.add_argument("--seeds", type=int, default=20, help="seeds per scenario (default 20)")
    parser.add_argument("--traces", type=int, default=3, help="seeds per scenario kept as full traces (default 3)")
    parser.add_argument("--out", type=Path, default=runner.ROOT / "site")
    parser.add_argument("--runs", type=Path, default=runner.ROOT / "runs", help="where raw simulator output goes")
    parser.add_argument("--part", metavar="K/N", help="fly only share K of N and write its data to part-K.json in --out")
    parser.add_argument("--merge", type=Path, metavar="DIR", help="build from the part-K.json files in DIR instead of flying")
    parser.add_argument("--live-only", action="store_true", help="only (re)write the live ground station page")
    args = parser.parse_args(argv)

    if args.live_only:
        found = write_live(args.out)
        print(f"live ground station written to {args.out / 'live'}" + ("" if found else " (no WebAssembly module found)"))
        return 0

    if args.seeds < 1:
        parser.error("--seeds must be positive")
    part, parts = map(int, (args.part or "1/1").split("/"))
    if not 1 <= part <= parts:
        parser.error("--part must be K/N with K from 1 to N")
    if args.merge:
        data = merge(args.merge)
    else:
        start = time.time()
        share = slice(part - 1, None, parts)
        runs = (r for name in runner.scenario_names()[share]
                for r in runner.run_many([name], range(1, args.seeds + 1), args.runs))
        data = build(runs, args.seeds, args.traces, time.time() - start)
        data.update(extras(args.runs, args.seeds, share))
        data["meta"]["wall_seconds"] = round(time.time() - start, 1)

    if args.part:
        written = args.out / f"part-{part}.json"
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_text(json.dumps({**data, "part": [part, parts]}), encoding="utf-8")
    else:
        data.pop("part", None)
        written = args.out / "index.html"
        write_live(args.out)
        (args.out / "tracks").mkdir(exist_ok=True)
        for s in data["scenarios"]:
            (args.out / "tracks" / f"{s['name']}.json").write_text(json.dumps(s.pop("tracks"), separators=(",", ":")), encoding="utf-8")
        (args.out / "data.js").write_text("window.KESTREL = " + json.dumps(data, separators=(",", ":")) + ";\n", encoding="utf-8")

    for s in data["scenarios"]:
        nees = {True: "ok", False: "FAIL", None: "not checked"}[s["ensemble_passed"]]
        print(f"{s['name']:22s} {s['passed']:3d}/{s['total']} runs pass, ensemble NEES {nees}")
    for swarm in data["swarm"]:
        for failure in swarm["failures"]:
            print(f"{swarm['name']} FAIL {failure}")
    o = data["overview"]
    print(f"{o['runs_passed']}/{o['runs_total']} runs pass; written to {written}")
    return int(o["runs_passed"] != o["runs_total"] or o["ensemble_passed"] != o["ensemble_checked"]
               or any(s["failures"] for s in data["swarm"]))


if __name__ == "__main__":
    raise SystemExit(main())
