"""Run a designed experiment over a scenario: every combination of factor levels on several seeds.

Batch analysis in the manner of AFSIM studies. An experiment file has key = value lines, with #
comments:

    scenario = armor_column            # a name in scenarios/, or a .cfg path beside the file
    seeds = 1-10                       # a range, or a list such as 1, 2, 5
    factor comm_drop = 0 | 0.2 | 0.4   # a scenario key and its levels, separated by |
    factor agents = 3 | 4
    measures = custody, shot_down      # metrics.swarm_metrics or metrics.compute names

Every design point (the full factorial of the factors' levels) runs on every seed, swarm scenarios
through kestrel_swarm and single-drone ones through kestrel_sim. For each point and measure the
summary gives the mean over seeds with a bootstrap 95 % interval, and how many seeds passed all of
the scenario's expect_ checks. A run that crashes counts as a failed seed with no measures.

    PYTHONPATH=tools python -m kestrel_tools.experiment experiments/armor_column_radio.exp --out results/radio

Writes experiment.csv (one row per point and seed) and experiment.md (the summary table).
"""

from __future__ import annotations

import argparse
import csv
import itertools
import math
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import metrics, rules, runner

RESAMPLES = 2000


@dataclass
class Experiment:
    scenario: str
    seeds: list[int]
    factors: list[tuple[str, list[str]]] = field(default_factory=list)
    measures: list[str] = field(default_factory=list)

    def points(self) -> list[tuple[str, ...]]:
        """The full factorial: one tuple of key=value overrides per design point."""
        return [tuple(p) for p in itertools.product(*([f"{key}={v}" for v in values] for key, values in self.factors))]


def _seeds(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        first, dash, last = part.strip().partition("-")
        out += list(range(int(first), int(last) + 1)) if dash else [int(first)]
    if not out or min(out) < 1 or len(set(out)) != len(out) or len(out) > 1000:
        raise ValueError(f"seeds: up to 1000 distinct positive numbers or ranges, got {spec!r}")
    return out


def parse(text: str, base: Path | None = None) -> Experiment:
    """An experiment file's text. A .cfg scenario path is taken relative to `base`."""
    scenario, seeds, factors, measures = "", [1], [], []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        key, eq, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not eq or not value:
            raise ValueError(f"line {number}: expected key = value, got {raw!r}")
        if key == "scenario":
            scenario = str(base / value) if base is not None and value.endswith(".cfg") else value
        elif key == "seeds":
            seeds = _seeds(value)
        elif key.startswith("factor "):
            name = key.removeprefix("factor ").strip()
            levels = [v.strip() for v in value.split("|")]
            if not name or " " in name or any(not v for v in levels) or name in (f for f, _ in factors):
                raise ValueError(f"line {number}: factor needs a new scenario key and |-separated levels, got {raw!r}")
            factors.append((name, levels))
        elif key == "measures":
            measures = [m.strip() for m in value.split(",") if m.strip()]
        else:
            raise ValueError(f"line {number}: unknown key {key!r} (scenario, seeds, factor <key>, measures)")
    if not scenario or not measures:
        raise ValueError("an experiment needs a scenario and measures")
    if not runner.scenario_path(scenario).is_file():
        raise ValueError(f"no scenario file {runner.scenario_path(scenario)}")
    return Experiment(scenario, seeds, factors, measures)


def interval(values: list[float], resamples: int = RESAMPLES, seed: int = 0) -> tuple[float, float, float]:
    """Mean and bootstrap 95 % interval (percentile method; a fixed seed keeps tables reproducible)."""
    x = np.asarray(values, dtype=float)
    if x.size == 0:
        return math.nan, math.nan, math.nan
    means = np.random.default_rng(seed).choice(x, size=(resamples, x.size)).mean(axis=1)
    return float(x.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def run_one(scenario: str, seed: int, overrides: tuple[str, ...], out: Path) -> tuple[dict | None, bool]:
    """One seed of one design point: its metrics (None if it crashed) and whether every check passed.
    A scenario the simulator refuses (exit 2) raises: the design itself is wrong."""
    swarm = int(float(runner.scenario_config(scenario, overrides).get("agents", "1"))) > 1
    try:
        if swarm:
            data = runner.run_swarm(scenario, seed, out, overrides)
            m = metrics.swarm_metrics(data)
            checks = rules.evaluate_swarm(data, m)
        else:
            run = runner.run(scenario, seed, out, overrides)
            m = metrics.compute(run)
            checks = rules.evaluate(run, m)
    except runner.InvalidScenario:
        raise
    except RuntimeError:
        return None, False
    return m, all(c.passed for c in checks)


def measure(m: dict | None, name: str) -> float | None:
    """A numeric measure of one run, or None when the run crashed or the measure has no sample."""
    if m is None:
        return None
    if name not in m:
        raise KeyError(f"unknown measure {name!r}; a run of this scenario has {', '.join(sorted(m))}")
    v = m[name]
    return float(v) if isinstance(v, (int, float)) and math.isfinite(float(v)) else None


def summarize(exp: Experiment, jobs: list[tuple[tuple[str, ...], int]], results: list[tuple[dict | None, bool]]) -> list[dict]:
    """Per design point: its factor levels, seeds run and passed, and (mean, low, high, samples) per measure."""
    rows = []
    for point in exp.points():
        mine = [r for (p, _), r in zip(jobs, results) if p == point]
        row = {"point": dict(o.split("=", 1) for o in point), "seeds": len(mine), "passed": sum(ok for _, ok in mine)}
        for name in exp.measures:
            values = [v for v in (measure(m, name) for m, _ in mine) if v is not None]
            row[name] = interval(values) + (len(values),)
        rows.append(row)
    return rows


def markdown(exp: Experiment, rows: list[dict]) -> str:
    keys = [k for k, _ in exp.factors]
    lines = [f"# Experiment on `{Path(exp.scenario).stem}`", "",
             f"{len(rows)} design points x {len(exp.seeds)} seeds. Each cell: mean over seeds [bootstrap 95 % interval].", "",
             "| " + " | ".join(keys + ["passed"] + exp.measures) + " |",
             "|" + "---|" * (len(keys) + 1 + len(exp.measures))]
    for row in rows:
        cells = [row["point"][k] for k in keys] + [f"{row['passed']}/{row['seeds']}"]
        for name in exp.measures:
            mean, lo, hi, n = row[name]
            cells.append("n/a" if n == 0 else f"{mean:.3g} [{lo:.3g}, {hi:.3g}]" + ("" if n == row["seeds"] else f" ({n} seeds)"))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def run(exp: Experiment, out_dir: Path, workers: int | None = None) -> list[dict]:
    """Runs every point on every seed; writes experiment.csv and experiment.md; returns the summary rows."""
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(p, s) for p in exp.points() for s in exp.seeds]
    with tempfile.TemporaryDirectory(prefix="kestrel_exp_") as tmp, ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(lambda k: run_one(exp.scenario, jobs[k][1], jobs[k][0], Path(tmp) / str(k)), range(len(jobs))))
    keys = [k for k, _ in exp.factors]
    with open(out_dir / "experiment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(keys + ["seed", "passed"] + exp.measures)
        for (point, seed), (m, ok) in zip(jobs, results):
            values = [measure(m, name) for name in exp.measures]
            w.writerow([o.split("=", 1)[1] for o in point] + [seed, int(ok)] + ["" if v is None else v for v in values])
    rows = summarize(exp, jobs, results)
    (out_dir / "experiment.md").write_text(markdown(exp, rows), encoding="utf-8")
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("experiment", type=Path, help="experiment file")
    ap.add_argument("--out", type=Path, default=Path("experiment-results"))
    ap.add_argument("--workers", type=int, help="runs at once (default: one per core)")
    args = ap.parse_args(argv)
    try:
        exp = parse(args.experiment.read_text(encoding="utf-8"), args.experiment.parent)
        run(exp, args.out, args.workers)
    except (OSError, ValueError, KeyError, runner.InvalidScenario) as e:
        print(f"experiment: {e}", file=sys.stderr)
        return 2
    print((args.out / "experiment.md").read_text(encoding="utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
