"""Regression report: fly every scenario with two builds of the autonomy and compare.

    python -m kestrel_tools.compare run --sim base/build/kestrel_sim --seeds 5 --out base.json
    python -m kestrel_tools.compare run --sim build/kestrel_sim --seeds 5 --out head.json
    python -m kestrel_tools.compare diff base.json head.json

Both builds fly this checkout's scenario files with the same seeds, so a difference is the
code's. `diff` writes Markdown (CI appends it to the pull request's job summary): seeds that pass
every check per scenario (none when an all-seed check such as filter consistency fails), and the
headline metrics, with changes over 10 % marked.
"""

from __future__ import annotations

import argparse
import json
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
CHANGE = 0.10  # relative change worth marking


def _median(values) -> float | None:
    values = [v for v in values if v is not None]
    return float(np.median(values)) if values else None


def summarize(seeds: int, workers: int | None = None) -> dict:
    """Every scenario with the build KESTREL_SIM points at."""
    jobs = [(n, "single") for n in runner.scenario_names()] + [(n, "swarm") for n in runner.swarm_names()] + [(n, "utm") for n in utm.utm_names()]

    def one(job):
        name, kind = job
        try:
            if kind == "single":
                runs = runner.run_many([name], range(1, seeds + 1), Path(tmp), workers=1, scores_only=True)
                scored = [(r.metrics, r.checks) for r in runs]
            elif kind == "swarm":
                runs = [runner.run_swarm(name, seed, Path(tmp)) for seed in range(1, seeds + 1)]
                scored = [(r["metrics"], r["checks"]) for r in runs]
            else:
                runs = [utm.run(name, seed, Path(tmp)) for seed in range(1, seeds + 1)]
                scored = [(m, utm.evaluate(r, m)) for r in runs for m in [utm.metrics(r)]]
            passed = sum(all(c.passed for c in checks) for _, checks in scored)
            if kind == "single" and not all(c.passed for c in runs[0].ensemble["checks"]):
                passed = 0
            return name, {
                "kind": kind, "seeds": seeds, "passed": passed,
                "metrics": {key: _median(m[key] for m, _ in scored) for key, _, _ in HEADLINES[kind]},
            }
        except Exception as err:  # a build that cannot fly a scenario (e.g. a key it does not know) is reported, not fatal
            return name, {"error": str(err).splitlines()[0][:200], "seeds": seeds}

    with tempfile.TemporaryDirectory(prefix="kestrel-compare-") as tmp, \
            ThreadPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        return dict(sorted(pool.map(one, jobs)))


def _num(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{x:.3g}" if abs(x) < 100 else f"{x:.0f}"


def diff(base: dict, head: dict) -> str:
    """Markdown comparison of two summaries."""
    lines = ["## Kestrel regression report", "",
             "Every scenario flown by the base branch's build and by this branch's, same scenario files and seeds. "
             f"Changes over {CHANGE:.0%} are marked ▲ (better) or ▼ (worse).", "",
             "| Scenario | Seeds passing (base → head) | Headline metrics (base → head) |",
             "| --- | --- | --- |"]
    worse = better = 0
    for name in sorted(set(base) | set(head)):
        b, h = base.get(name, {}), head.get(name, {})
        if "error" in h or "metrics" not in h:
            lines.append(f"| `{name}` | ⚠️ head could not fly it: {h.get('error', 'missing')} | |")
            worse += 1
            continue
        if "error" in b or "metrics" not in b:
            lines.append(f"| `{name}` | new, or base cannot fly it → {h['passed']}/{h['seeds']} | |")
            continue
        mark = ""
        if h["passed"] < b["passed"]:
            mark, worse = " ❌", worse + 1
        elif h["passed"] > b["passed"]:
            mark, better = " ✅", better + 1
        cells = []
        for key, label, lower in HEADLINES[h["kind"]]:
            x, y = b["metrics"].get(key), h["metrics"].get(key)
            arrow = ""
            if x is not None and y is not None and abs(y - x) > CHANGE * max(abs(x), 1e-9):
                arrow = " ▲" if (y < x) == lower else " ▼"
            cells.append(f"{label} {_num(x)} → {_num(y)}{arrow}")
        lines.append(f"| `{name}` | {b['passed']}/{b['seeds']} → {h['passed']}/{h['seeds']}{mark} | {'; '.join(cells)} |")
    lines += ["", f"**{worse} scenario(s) lost a passing seed or could not fly; {better} gained one.**", ""]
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
