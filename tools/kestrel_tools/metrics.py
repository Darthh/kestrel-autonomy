"""Errors and filter consistency of telemetry that Python holds: recorded flights, and the dashboard's charts.

Simulated flights are scored in C++ (src/simulation/scoring.cpp): `runner.run` returns their metrics and checks.
"""

from __future__ import annotations

import math

import numpy as np

from .runner import Run

# Two-sided 95 % bounds of a chi-square variable with 3 degrees of freedom: a consistent
# filter's 3-D position NEES should land inside them about 95 % of the time.
NEES_BOUNDS_3DOF = (0.216, 9.348)
CHI2_95_2D = 2.447746830680816  # sqrt(chi2.ppf(0.95, df=2))


def horizontal_error(run: Run) -> np.ndarray:
    return np.hypot(run.col("ex") - run.col("px"), run.col("ey") - run.col("py"))


def horizontal_sigma(run: Run) -> np.ndarray:
    return np.sqrt(run.col("pxx") + run.col("pyy"))


def position_nees(run: Run) -> np.ndarray:
    """Normalized estimation error squared, e' P^-1 e, of the 3-D position at each sample."""
    t = run.telemetry
    e = np.stack([t["ex"] - t["px"], t["ey"] - t["py"], t["ez"] - t["pz"]], axis=1)
    P = np.empty((len(e), 3, 3))
    P[:, 0, 0], P[:, 1, 1], P[:, 2, 2] = t["pxx"], t["pyy"], t["pzz"]
    P[:, 0, 1] = P[:, 1, 0] = t["pxy"]
    P[:, 0, 2] = P[:, 2, 0] = t["pxz"]
    P[:, 1, 2] = P[:, 2, 1] = t["pyz"]
    return np.einsum("ni,ni->n", e, np.linalg.solve(P, e[..., None])[..., 0])


def chi2_quantile(z: float, dof: int) -> float:
    """Chi-square quantile for the standard-normal quantile z (Wilson-Hilferty; good for dof >= 3)."""
    return dof * (1.0 - 2.0 / (9.0 * dof) + z * math.sqrt(2.0 / (9.0 * dof))) ** 3


def ensemble_nees(runs: list[Run]) -> dict:
    """Average NEES across N runs of one scenario at each time step (Bar-Shalom's ANEES test).

    One run's NEES samples are correlated in time, so a single run says little about
    consistency. Averaged over N independent runs, N * ANEES is chi-square with 3N dof.
    """
    n = min(len(r.col("t")) for r in runs)
    anees = np.mean([position_nees(r)[:n] for r in runs], axis=0)
    dof = 3 * len(runs)
    lo, hi = chi2_quantile(-1.95996, dof) / len(runs), chi2_quantile(1.95996, dof) / len(runs)
    return {
        "t": runs[0].col("t")[:n],
        "anees": anees,
        "bounds": (lo, hi),
        "inside": float(np.mean((anees > lo) & (anees < hi))),
        "mean": float(np.mean(anees)),
    }
