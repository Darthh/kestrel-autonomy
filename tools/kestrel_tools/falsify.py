"""Search a scenario's operating envelope for flights that break its own expectations.

Monte Carlo over seeds answers "does it work on average"; this answers "where does it break".
You say which scenario keys may vary and over what range, as templates whose {lo:hi}
placeholders are sampled; the cross-entropy method then steers the samples toward the least
robust flights. Robustness is the smallest margin of the scenario's expect_* checks (rules.py),
so a negative score is a failure. Every failure found is written out as a scenario file that
reproduces it, ready to become a regression test.

    python -m kestrel_tools.falsify gps_denied_survey \\
        --vary "wind_speed={0:10}" --vary "wind_from={0:360}" \\
        --vary "gps_outages={20:120}-{+120:300}" --vary "vo_bias_sigma={0.05:0.3}"

A placeholder {+lo:hi} adds to the value of the placeholder before it, so windows stay ordered.
Exit status 1 means the search found a failure inside the envelope.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import rules, runner

PLACEHOLDER = re.compile(r"\{(\+?)(-?[\d.]+):(-?[\d.]+)\}")


@dataclass
class Knob:
    key: str
    template: str
    ranges: list[tuple[bool, float, float]]  # (relative to the previous placeholder, lo, hi)

    @staticmethod
    def parse(spec: str) -> Knob:
        key, sep, template = spec.partition("=")
        ranges = [(m[1] == "+", float(m[2]), float(m[3])) for m in PLACEHOLDER.finditer(template)]
        if not sep or not ranges or any(hi < lo for _, lo, hi in ranges) or (ranges[0][0]):
            raise ValueError(f"--vary {spec!r}: expected key=template with {{lo:hi}} placeholders")
        return Knob(key.strip(), template.strip(), ranges)

    def fill(self, unit: np.ndarray) -> str:
        """Maps one point of [0, 1]^dims to the key's value."""
        values: list[float] = []
        for (relative, lo, hi), u in zip(self.ranges, unit):
            v = lo + float(u) * (hi - lo)
            values.append(values[-1] + v if relative else v)
        it = iter(values)
        return PLACEHOLDER.sub(lambda _: f"{next(it):.4g}", self.template)


def overrides(knobs: list[Knob], x: np.ndarray) -> tuple[str, ...]:
    """One point of [0, 1]^dims (all knobs' placeholders in order) as key=value overrides."""
    parts, at = [], 0
    for k in knobs:
        parts.append(f"{k.key}={k.fill(x[at:at + len(k.ranges)])}")
        at += len(k.ranges)
    return tuple(parts)


@dataclass
class Candidate:
    unit: np.ndarray
    overrides: tuple[str, ...]
    robustness: float = float("inf")
    seed: int = 0
    failed: list[str] = field(default_factory=list)


def evaluate(scenario: str, overrides: tuple[str, ...], seeds: list[int], root: Path) -> tuple[float, int, list[str]]:
    """The worst robustness over seeds, the seed it came from, and that run's failed checks."""
    worst = (float("inf"), seeds[0], [])
    for seed in seeds:
        try:
            checks = rules.evaluate(runner.run(scenario, seed, root, overrides))
        except runner.InvalidScenario as e:
            return float("inf"), seed, [f"invalid: {e}"]
        except RuntimeError as e:
            return -float("inf"), seed, [f"simulator crashed or timed out: {e}"]
        score = rules.robustness(checks)
        if score < worst[0]:
            worst = (score, seed, [str(c) for c in checks if not c.passed])
    return worst


def search(scenario: str, knobs: list[Knob], seeds: list[int], iterations: int = 6, population: int = 16,
           elite: float = 0.25, rng_seed: int = 0, workers: int | None = None) -> list[Candidate]:
    """Cross-entropy search for the least robust flights. Returns every candidate, worst first."""
    dims = sum(len(k.ranges) for k in knobs)
    rng = np.random.default_rng(rng_seed)
    mean, std = np.full(dims, 0.5), np.full(dims, 0.3)
    tried: list[Candidate] = []
    with tempfile.TemporaryDirectory(prefix="kestrel_falsify_") as tmp, ThreadPoolExecutor(workers) as pool:
        for it in range(iterations):
            batch = []
            for x in np.clip(rng.normal(mean, std, (population, dims)), 0.0, 1.0):
                batch.append(Candidate(x, overrides(knobs, x)))

            def run_one(job: tuple[int, Candidate]) -> None:
                i, c = job
                root = Path(tmp) / f"{it}_{i}"
                c.robustness, c.seed, c.failed = evaluate(scenario, c.overrides, seeds, root)
                shutil.rmtree(root, ignore_errors=True)  # telemetry adds up over a search

            list(pool.map(run_one, enumerate(batch)))
            tried += batch
            ranked = sorted((c for c in batch if c.robustness < float("inf")), key=lambda c: c.robustness)
            best = ranked[: max(2, int(elite * population))]
            if len(best) >= 2:
                pts = np.array([c.unit for c in best])
                mean, std = pts.mean(axis=0), np.maximum(pts.std(axis=0), 0.03)
    return sorted(tried, key=lambda c: c.robustness)


def distinct_failures(candidates: list[Candidate], keep: int, spacing: float = 0.1) -> list[Candidate]:
    """The worst failures, skipping any within `spacing` (in unit space) of one already kept."""
    out: list[Candidate] = []
    for c in candidates:
        if c.robustness >= 0.0 or len(out) >= keep:
            break
        if all(np.max(np.abs(c.unit - o.unit)) > spacing for o in out):
            out.append(c)
    return out


def write_scenario(base: str, c: Candidate, path: Path) -> Path:
    """The base scenario with the failing values appended (later assignments win)."""
    name = path.stem
    lines = [runner.scenario_path(base).read_text(encoding="utf-8").rstrip(), "",
             f"# Found by kestrel_tools.falsify: robustness {c.robustness:.3f} on seed {c.seed}.",
             *(f"#   {line}" for f in c.failed for line in f.splitlines()), f"name = {name}", f"seed = {c.seed}", *(o.replace("=", " = ", 1) for o in c.overrides)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("scenario", help="scenario name in scenarios/, or a .cfg path")
    ap.add_argument("--vary", action="append", required=True, help="key=template, e.g. 'wind_speed={0:10}'")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1], help="each candidate is scored on its worst seed")
    ap.add_argument("--iterations", type=int, default=6)
    ap.add_argument("--population", type=int, default=16)
    ap.add_argument("--keep", type=int, default=3, help="failures to write out")
    ap.add_argument("--out", type=Path, default=runner.ROOT / "runs" / "falsified")
    ap.add_argument("--rng-seed", type=int, default=0)
    args = ap.parse_args(argv)

    knobs = [Knob.parse(v) for v in args.vary]
    tried = search(args.scenario, knobs, args.seeds, args.iterations, args.population, rng_seed=args.rng_seed)
    print(f"{len(tried)} flights; least robust first:")
    for c in tried[:5]:
        print(f"  {c.robustness:+.3f} seed {c.seed}  " + "  ".join(c.overrides))
    if not tried or tried[0].robustness == float("inf"):
        print("No valid, scored flights. Check the scenario, expectations and search bounds.", file=sys.stderr)
        return 2
    failures = distinct_failures(tried, args.keep)
    args.out.mkdir(parents=True, exist_ok=True)
    stem = runner.scenario_path(args.scenario).stem
    for i, c in enumerate(failures, 1):
        print("wrote", write_scenario(args.scenario, c, args.out / f"{stem}_falsified_{i}.cfg"), "-", "; ".join(c.failed))
    if tried[0].robustness < 0:
        if not failures:
            print("Failure:", "; ".join(tried[0].failed))
        return 1
    print("no failure found inside the envelope")
    return 0


if __name__ == "__main__":
    sys.exit(main())
