"""Which uncertain inputs drive a result, and how likely a rare failure is.

Two questions over a scenario's envelope, with the inputs given as falsify.py templates
(each {lo:hi} placeholder is one input, uniform over its range):

  sobol    Global sensitivity. Saltelli sampling and Sobol indices: first-order S1 (the share
           of the output's variance an input causes on its own) and total ST (including every
           interaction it takes part in), with bootstrap 95 % intervals. The run's random seed is
           an input too, so you see how much is just the noise of one flight.
  failure  The probability that a flight breaks one of the scenario's expect_* limits
           (robustness < 0, see rules.py), by cross-entropy importance sampling, with a 95 %
           interval and the number of plain Monte Carlo runs the same interval would cost.

    python -m kestrel_tools.sensitivity sobol gps_denied_survey -n 64 \\
        --vary "wind_speed={0:12}" --vary "accel_noise={0.02:0.3}" --vary "vo_delay={0:0.3}" \\
        --metric landing_error --metric max_err_denied
    python -m kestrel_tools.sensitivity failure gps_denied_survey --runs 100 \\
        --vary "wind_speed={0:15}" --vary "vo_bias_sigma={0.02:0.4}"

The estimators are plain numpy and work on any function of the unit cube (see the tests).
"""

from __future__ import annotations

import argparse
import math
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from . import falsify, metrics, rules, runner

Model = Callable[[np.ndarray], np.ndarray]  # (n, dims) points of [0, 1]^dims -> (n, outputs)


# --- Sobol indices --------------------------------------------------------------------------

def saltelli_points(dims: int, n: int, rng: np.random.Generator) -> np.ndarray:
    """The n * (dims + 2) points Saltelli's scheme evaluates: A, B, then A with column i from B."""
    a, b = rng.random((n, dims)), rng.random((n, dims))
    ab = np.repeat(a[None], dims, axis=0)
    for i in range(dims):
        ab[i, :, i] = b[:, i]
    return np.concatenate([a, b, ab.reshape(-1, dims)])


@dataclass
class Sobol:
    s1: np.ndarray        # first-order index per input
    st: np.ndarray        # total index per input
    s1_ci: np.ndarray     # (2, dims) bootstrap 95 % interval
    st_ci: np.ndarray
    rows: int             # base samples used (rows with any missing output are dropped)


def sobol_indices(y: np.ndarray, dims: int, resamples: int = 500, rng: np.random.Generator | None = None) -> Sobol:
    """Indices from outputs at saltelli_points (one output column). First order: Saltelli et al.
    (2010); total: Jansen (1999). Both are unbiased; the intervals bootstrap over base rows."""
    n = len(y) // (dims + 2)
    fa, fb, fab = y[:n], y[n:2 * n], y[2 * n:].reshape(dims, n)
    keep = np.isfinite(fa) & np.isfinite(fb) & np.isfinite(fab).all(axis=0)
    fa, fb, fab = fa[keep], fb[keep], fab[:, keep]

    def estimate(idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        a, b, ab = fa[idx], fb[idx], fab[:, idx]
        var = np.var(np.concatenate([a, b]))
        if var == 0.0:
            return np.zeros(dims), np.zeros(dims)
        return np.mean(b * (ab - a), axis=1) / var, 0.5 * np.mean((a - ab) ** 2, axis=1) / var

    m = len(fa)
    if m < 2:
        raise ValueError("fewer than two complete Saltelli rows: the metric is missing on most runs")
    s1, st = estimate(np.arange(m))
    rng = rng or np.random.default_rng(0)
    boot = [estimate(rng.integers(0, m, m)) for _ in range(resamples)]
    s1_ci = np.percentile([b[0] for b in boot], [2.5, 97.5], axis=0)
    st_ci = np.percentile([b[1] for b in boot], [2.5, 97.5], axis=0)
    return Sobol(s1, st, s1_ci, st_ci, m)


# --- Rare-event probability -----------------------------------------------------------------

_erf = np.vectorize(math.erf)


def _to_unit(z: np.ndarray) -> np.ndarray:
    """Standard normal -> uniform: the inputs are uniform, the sampler works in normal space."""
    return 0.5 * (1.0 + _erf(z / math.sqrt(2.0)))


@dataclass
class Failure:
    p: float               # failure probability
    ci: tuple[float, float]
    runs: int              # every model evaluation the estimate cost, adaptive levels included
    failures: int          # failures in the final importance-sampling stage
    levels: list[float]    # each cross-entropy level's threshold (adaptive runs = len(levels) * n)
    reached: bool          # False: the proposal never got there; p stays unbiased but its interval is shaky
    ess: float             # effective sample size of the final stage
    mc_equivalent: float   # plain Monte Carlo runs for the same standard error
    mean: np.ndarray       # final proposal, in standard-normal space: where failures live
    sigma: np.ndarray


def failure_probability(score: Callable[[np.ndarray], np.ndarray], dims: int, n: int = 100,
                        n_final: int | None = None, rho: float = 0.1, alpha: float = 0.7, max_levels: int = 8,
                        rng: np.random.Generator | None = None) -> Failure:
    """P(score(u) < 0) for u uniform on [0, 1]^dims, by the multilevel cross-entropy method
    (Rubinstein & Kroese) with a Gaussian proposal in standard-normal space, then one
    importance-sampling stage whose weights are exact likelihood ratios."""
    rng = rng or np.random.default_rng(0)
    n_final = n_final or n
    mean, sigma = np.zeros(dims), np.ones(dims)

    def draw(count: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        z = mean + sigma * rng.standard_normal((count, dims))
        log_w = np.sum(-0.5 * z**2 + 0.5 * ((z - mean) / sigma) ** 2 + np.log(sigma), axis=1)
        return z, np.asarray(score(_to_unit(z)), dtype=float), log_w

    # Stops adapting after three levels without a new lowest threshold: then the rarity is in
    # something the proposal cannot steer (on the simulator, the noise of the run itself).
    # Smoothing, a wide sigma floor and one refit once failures are reached keep the proposal from
    # collapsing onto a corner of the failure region (tuned on the tests' 1e-4 box: ~93 % coverage).
    runs, levels, reached, refit = 0, [], False, 1
    stalled = lambda: len(levels) > 3 and min(levels[-3:]) >= min(levels[:-3])  # noqa: E731
    while len(levels) < max_levels and (not reached or refit) and not stalled():
        refit -= reached
        z, s, log_w = draw(n)
        runs += n
        gamma = max(float(np.quantile(s, rho)), 0.0)
        levels.append(gamma)
        reached = reached or gamma == 0.0
        elite = s <= gamma
        we = np.exp(log_w[elite] - log_w[elite].max())  # normalised in logs: far proposals underflow
        we /= we.sum()
        fit_mean = we @ z[elite]
        fit_sigma = np.sqrt(we @ (z[elite] - fit_mean) ** 2)
        mean = alpha * fit_mean + (1 - alpha) * mean
        sigma = np.maximum(alpha * fit_sigma + (1 - alpha) * sigma, 0.5)

    z, s, log_w = draw(n_final)
    w = np.exp(log_w)
    runs += n_final
    hits = (s < 0.0) * w
    p = float(hits.mean())
    se = float(hits.std(ddof=1) / math.sqrt(n_final))
    ess = float(w.sum() ** 2 / (w**2).sum())
    mc = p * (1.0 - p) / se**2 if se > 0 else math.inf
    return Failure(p, (max(p - 1.96 * se, 0.0), p + 1.96 * se), runs, int((s < 0).sum()),
                   levels, reached, ess, mc, mean, sigma)


def monte_carlo(score: Callable[[np.ndarray], np.ndarray], dims: int, n: int,
                rng: np.random.Generator | None = None) -> tuple[float, tuple[float, float]]:
    """Plain Monte Carlo with a Wilson 95 % interval (sane when no failure is seen)."""
    rng = rng or np.random.default_rng(1)
    k = int((np.asarray(score(rng.random((n, dims)))) < 0.0).sum())
    zc, p = 1.96, k / n
    centre = (p + zc**2 / (2 * n)) / (1 + zc**2 / n)
    half = zc * math.sqrt(p * (1 - p) / n + zc**2 / (4 * n**2)) / (1 + zc**2 / n)
    return p, (max(centre - half, 0.0), min(centre + half, 1.0))


# --- The simulator as a model ---------------------------------------------------------------

def factor_names(knobs: list[falsify.Knob]) -> list[str]:
    return [k.key if len(k.ranges) == 1 else f"{k.key}[{i}]" for k in knobs for i in range(len(k.ranges))]


def _seed(u: float) -> int:
    return 1 + int(u * 999_999)  # the run's noise, as one more uniform input


def sim_model(scenario: str, knobs: list[falsify.Knob], outputs: list[str], workers: int | None = None) -> Model:
    """Runs the scenario once per point. The point's last coordinate picks the seed; the others
    fill the knobs. Outputs are metrics.compute names, or 'robustness' (expect_* margin)."""

    def one(job: tuple[int, np.ndarray], tmp: str) -> list[float]:
        i, x = job
        root = Path(tmp) / str(i)
        try:
            run = runner.run(scenario, _seed(x[-1]), root, falsify.overrides(knobs, x[:-1]))
        except runner.InvalidScenario as e:
            raise ValueError(f"the --vary ranges produce an invalid scenario: {e}") from e
        except RuntimeError:
            return [-math.inf if o == "robustness" else math.nan for o in outputs]  # crash = failure
        m = metrics.compute(run)
        shutil.rmtree(root, ignore_errors=True)
        return [rules.robustness(rules.evaluate(run, m)) if o == "robustness"
                else (float(m[o]) if m[o] is not None else math.nan) for o in outputs]

    def model(points: np.ndarray) -> np.ndarray:
        with tempfile.TemporaryDirectory(prefix="kestrel_sens_") as tmp, ThreadPoolExecutor(workers) as pool:
            return np.array(list(pool.map(lambda job: one(job, tmp), enumerate(points))))

    return model


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("study", choices=["sobol", "failure"])
    ap.add_argument("scenario", help="scenario name in scenarios/, or a .cfg path")
    ap.add_argument("--vary", action="append", required=True, help="key=template, e.g. 'wind_speed={0:10}'")
    ap.add_argument("--metric", action="append", help="sobol: metrics.compute output(s), default landing_error")
    ap.add_argument("-n", type=int, default=64, help="sobol: base samples; runs = n * (inputs + 2)")
    ap.add_argument("--runs", type=int, default=100, help="failure: runs per cross-entropy level and final stage")
    ap.add_argument("--levels", type=int, default=8, help="failure: most cross-entropy levels")
    ap.add_argument("--mc-runs", type=int, default=0, help="failure: also run plain Monte Carlo with this many runs")
    ap.add_argument("--rng-seed", type=int, default=0)
    ap.add_argument("--workers", type=int)
    args = ap.parse_args(argv)

    knobs = [falsify.Knob.parse(v) for v in args.vary]
    names = factor_names(knobs) + ["seed (noise)"]
    dims, rng = len(names), np.random.default_rng(args.rng_seed)

    if args.study == "sobol":
        outputs = args.metric or ["landing_error"]
        y = sim_model(args.scenario, knobs, outputs, args.workers)(saltelli_points(dims, args.n, rng))
        print(f"{args.scenario}: {len(y)} runs, n = {args.n}")
        for j, out in enumerate(outputs):
            col = y[:, j]
            r = sobol_indices(col, dims, rng=rng)
            print(f"\n{out}: mean {np.nanmean(col):.3g}, sd {np.nanstd(col):.3g}, {r.rows}/{args.n} complete rows")
            print(f"  {'input':24} {'S1':>6} {'95% CI':>15} {'ST':>6} {'95% CI':>15}")
            for i, name in enumerate(names):
                print(f"  {name:24} {r.s1[i]:6.2f} [{r.s1_ci[0, i]:5.2f}, {r.s1_ci[1, i]:5.2f}] "
                      f"{r.st[i]:6.2f} [{r.st_ci[0, i]:5.2f}, {r.st_ci[1, i]:5.2f}]")
        return 0

    # The seed is not importance-sampled: it is hash-like, so every run draws it from its own
    # (uniform) distribution under both the nominal and the proposal, and it cancels in the weights.
    model = sim_model(args.scenario, knobs, ["robustness"], args.workers)
    seeds = np.random.default_rng(args.rng_seed + 2)
    score = lambda u: model(np.column_stack([u, seeds.random(len(u))]))[:, 0]  # noqa: E731
    dims -= 1
    f = failure_probability(score, dims, args.runs, max_levels=args.levels, rng=rng)
    print(f"{args.scenario}: P(an expect_* limit breaks) = {f.p:.3g}, 95% CI [{f.ci[0]:.3g}, {f.ci[1]:.3g}]")
    print(f"  {f.runs} runs ({len(f.levels)} cross-entropy levels + {args.runs} final), {f.failures} failures in the final stage,"
          f" effective sample size {f.ess:.0f}")
    print("  level thresholds (robustness): " + ", ".join(f"{g:.3f}" for g in f.levels))
    print(f"  plain Monte Carlo would need about {f.mc_equivalent:.0f} runs for the same standard error")
    if not f.reached:
        print("  WARNING: the proposal never reached the failure region. The estimate is still unbiased,"
              " but its interval comes from few failures: compare it with plain Monte Carlo (--mc-runs).")
    print("  failures concentrate at (unit range): " + ", ".join(
        f"{n} {u:.2f}" for n, u in zip(names, _to_unit(f.mean))))
    if args.mc_runs:
        p, ci = monte_carlo(score, dims, args.mc_runs, np.random.default_rng(args.rng_seed + 1))
        print(f"  plain Monte Carlo, {args.mc_runs} runs: {p:.3g}, 95% CI [{ci[0]:.3g}, {ci[1]:.3g}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
