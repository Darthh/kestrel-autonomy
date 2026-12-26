"""Regression report: fly every scenario with two builds of the autonomy and compare.

    python -m kestrel_tools.compare run --sim base/build/kestrel_sim --seeds 5 --out base.json
    python -m kestrel_tools.compare run --sim build/kestrel_sim --seeds 5 --out head.json
    python -m kestrel_tools.compare diff base.json head.json

Both builds fly this checkout's scenario files with the same seeds, so a difference is the
code's. `diff` writes Markdown (CI appends it to the pull request's job summary): seeds that pass
every check per scenario (none when an all-seed check such as filter consistency fails), and the
headline metrics, with changes over 10 % marked. The report also pairs individual seed outcomes
and shows tail distances and return-home decision delays with the worst seed for each.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import runner, utm

# Headline numbers per scenario kind: (key, label, lower is better).
SINGLE = [("rmse_h", "RMS error (m)", True), ("max_err", "max error (m)", True), ("nees_in_bounds", "NEES in bounds", False),
          ("end_time", "flight time (s)", True)]
SWARM = [("coverage_time", "survey time (s)", True), ("lanes_completed", "lanes done", False),
         ("max_nav_error", "max nav error (m)", True)]
UTM = [("min_separation", "flight separation (m)", False), ("traffic_miss", "traffic clearance (m)", False),
       ("completed", "flights completed", False)]
HEADLINES = {"single": SINGLE, "swarm": SWARM, "utm": UTM}
TAILS = {"landing_error": "Landing distance (m)", "rth_after_vo_loss": "RTH after VO loss (s)",
         "rth_after_link_loss": "RTH after link loss (s)"}
CHANGE = 0.10  # relative change worth marking


def _median(values) -> float | None:
    values = [v for v in values if v is not None]
    return float(np.median(values)) if values else None


def _pass_ci(passed, n):
    """95% Wilson interval for the individual seed checks, before any ensemble gate."""
    z = 1.959963984540054
    center = passed + z * z / 2
    radius = z * math.sqrt(passed * (n - passed) / n + z * z / 4)
    return [max(0., (center - radius) / (n + z*z)), min(1., (center + radius) / (n + z*z))]


def _tail(samples):
    if not samples:
        return dict(count=0, p50=None, p95=None, p99=None, worst=None, worst_seed=None)
    percentiles = np.percentile(list(samples.values()), (50, 95, 99)).tolist()
    seed = max(samples, key=lambda s: (samples[s], -s))
    return dict(count=len(samples), p50=percentiles[0], p95=percentiles[1], p99=percentiles[2],
                worst=samples[seed], worst_seed=seed)


def _summary(kind, scored, ensemble_passed=True):
    # String keys survive writing and reading the JSON summary unchanged.
    results = {str(seed): {"passed": all(c.passed for c in checks), "outcome": outcome}
               for seed, _, checks, outcome in scored}
    passed = sum(r["passed"] for r in results.values())
    row = {
        "kind": kind, "seeds": len(scored), "passed": passed if ensemble_passed else 0,
        "metrics": {key: _median(m[key] for _, m, _, _ in scored) for key, _, _ in HEADLINES[kind]},
        "per_seed": results, "ensemble_passed": ensemble_passed, "pass_ci95": _pass_ci(passed, len(scored)),
    }
    if kind == "single":
        row["tails"] = {}
        for key in TAILS:
            samples = {seed: m[key] for seed, m, _, _ in scored if m.get(key) is not None}
            if key == "landing_error" and all(key in m for _, m, _, _ in scored):
                row["nonlanded_seeds"] = sorted(seed for seed, m, _, _ in scored if m[key] is None)
            if samples or (key == "landing_error" and "nonlanded_seeds" in row):
                row["tails"][key] = _tail(samples)
    return row


def summarize(seeds: int, workers: int | None = None) -> dict:
    """Every scenario with the build KESTREL_SIM points at."""
    jobs = [(n, "single") for n in runner.scenario_names()] + [(n, "swarm") for n in runner.swarm_names()] + [(n, "utm") for n in utm.utm_names()]

    def one(job):
        name, kind = job
        ids = range(1, seeds + 1)
        try:
            if kind == "single":
                runs = runner.run_many([name], ids, Path(tmp), workers=1)
                scored = [(r.seed, r.metrics, r.checks, r.metrics.get("outcome")) for r in runs]
                ensemble = runs[0].ensemble
                return name, _summary(kind, scored, ensemble is None or all(c.passed for c in ensemble["checks"]))
            elif kind == "swarm":
                runs = [runner.run_swarm(name, seed, Path(tmp)) for seed in ids]
                scored = [(seed, r["metrics"], r["checks"], [a["outcome"] for a in r.get("agent_runs", [])])
                          for seed, r in zip(ids, runs)]
            else:
                runs = [utm.run(name, seed, Path(tmp)) for seed in ids]
                scored = [(seed, m, utm.evaluate(r, m), [f["outcome"] for f in r["flights"]])
                          for seed, r in zip(ids, runs) for m in [utm.metrics(r)]]
            return name, _summary(kind, scored)
        except Exception as err:  # a build that cannot fly a scenario (e.g. a key it does not know) is reported, not fatal
            return name, {"error": str(err).splitlines()[0][:200], "seeds": seeds}

    with tempfile.TemporaryDirectory(prefix="kestrel-compare-") as tmp, \
            ThreadPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        return dict(sorted(pool.map(one, jobs)))


def _num(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{x:.3g}" if abs(x) < 100 else f"{x:.0f}"


def _change(x, y, lower=True):
    arrow = ""
    if x is not None and y is not None and abs(y - x) > CHANGE * max(abs(x), 1e-9):
        arrow = " ▲" if (y < x) == lower else " ▼"
    return f"{_num(x)} → {_num(y)}{arrow}"


def _seed_changes(base, head):
    if "per_seed" not in base or "per_seed" not in head:
        return head["passed"] < base["passed"], head["passed"] > base["passed"], []
    missed, gained, details = [], [], []
    common = base["per_seed"].keys() & head["per_seed"].keys()
    for seed in sorted(common, key=int):
        b, h = base["per_seed"][seed], head["per_seed"][seed]
        old, new = b["passed"] and base["ensemble_passed"], h["passed"] and head["ensemble_passed"]
        if old != new:
            (missed if old else gained).append(seed)
        if b["outcome"] != h["outcome"]:
            details.append(f"seed {seed} ({b['outcome']} → {h['outcome']})")
    if missed:
        details.append("lost " + ", ".join(missed))
    if gained:
        details.append("gained " + ", ".join(gained))
    if len(common) != base["seeds"] or len(common) != head["seeds"]:
        details.append(f"paired {len(common)} common seeds")
    for label, row in (("base", base), ("head", head)):
        if not row["ensemble_passed"]:
            details.append(f"{label} ensemble failed")
    intervals = [f"{lo:.0%}–{hi:.0%}" for lo, hi in (base["pass_ci95"], head["pass_ci95"])]
    details.append(" → ".join(intervals))
    return bool(missed), bool(gained), details


def _tail_rows(name, base, head):
    def worst(stats):
        seed = stats.get("worst_seed")
        return "—" if seed is None else f"{_num(stats['worst'])} (seed {seed})"

    def missed(row):
        seeds = row.get("nonlanded_seeds")
        return "—" if seeds is None else str(len(seeds)) + (f" (seeds {', '.join(map(str, seeds))})" if seeds else "")

    for key, label in TAILS.items():
        b, h = (row.get("tails", {}).get(key, {}) for row in (base, head))
        if not b and not h:
            continue
        counts = f"{_num(b.get('count'))} → {_num(h.get('count'))}"
        percentiles = " | ".join(_change(b.get(p), h.get(p)) for p in ("p50", "p95", "p99"))
        absent = f"{missed(base)} → {missed(head)}" if key == "landing_error" else "—"
        yield f"| `{name}` | {label} | {counts} | {percentiles} | {worst(b)} → {worst(h)} | {absent} |"


def diff(base: dict, head: dict) -> str:
    """Markdown comparison of two summaries."""
    lines = ["## Kestrel regression report", "",
             "Every scenario flown by the base branch's build and by this branch's, same scenario files and seeds. "
             f"Changes over {CHANGE:.0%} are marked ▲ (better) or ▼ (worse). "
             "95% Wilson intervals describe individual pass rates before ensemble checks.", "",
             "| Scenario | Seeds passing (base → head) | Headline metrics (base → head) |",
             "| --- | --- | --- |"]
    worse = better = 0
    tails = []
    for name in sorted(set(base) | set(head)):
        b, h = base.get(name, {}), head.get(name, {})
        tails.extend(_tail_rows(name, b, h))
        if "error" in h or "metrics" not in h:
            lines.append(f"| `{name}` | ⚠️ head could not fly it: {h.get('error', 'missing')} | |")
            worse += 1
            continue
        if "error" in b or "metrics" not in b:
            lines.append(f"| `{name}` | new, or base cannot fly it → {h['passed']}/{h['seeds']} | |")
            continue
        lost, gained, details = _seed_changes(b, h)
        worse += lost
        better += gained
        mark = (" ❌" if lost else "") + (" ✅" if gained else "")
        cells = []
        for key, label, lower in HEADLINES[h["kind"]]:
            x, y = b["metrics"].get(key), h["metrics"].get(key)
            cells.append(f"{label} {_change(x, y, lower)}")
        counts = f"{b['passed']}/{b['seeds']} → {h['passed']}/{h['seeds']}{mark}"
        lines.append(f"| `{name}` | {'<br>'.join([counts, *details])} | {'; '.join(cells)} |")
    lines += ["", f"**{worse} scenario(s) lost a passing seed or could not fly; {better} gained one.**", ""]
    if tails:
        lines += ["### Landing distance and return-home decision time", "",
                  "Percentiles describe recorded samples only. Flights without a landing are counted separately. "
                  "Return-home (RTH) delays measure time from the loss to the decision.", "",
                  "| Scenario | Metric | Samples | p50 | p95 | p99 | Worst | Flights that did not land |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |", *tails, ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="fly every scenario with one build and write a summary")
    run.add_argument("--sim", required=True, help="the build's kestrel_sim (kestrel_swarm and kestrel_utm must sit beside it)")
    run.add_argument("--seeds", type=int, default=5)
    run.add_argument("--out", type=Path, required=True)
    compare = sub.add_parser("diff", help="Markdown comparison of two summaries")
    compare.add_argument("base", type=Path)
    compare.add_argument("head", type=Path)
    args = parser.parse_args(argv)
    if args.command == "run":
        if args.seeds < 1:
            parser.error("--seeds must be positive")
        os.environ["KESTREL_SIM"] = str(Path(args.sim).absolute())
        runner.find_sim()
        args.out.write_text(json.dumps(summarize(args.seeds), indent=1) + "\n", encoding="utf-8")
        return 0
    sys.stdout.write(diff(json.loads(args.base.read_text(encoding="utf-8")), json.loads(args.head.read_text(encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
