"""Errors and filter consistency of telemetry that Python holds: recorded flights, and the dashboard's charts.

Simulated flights are scored in C++ (src/scoring.cpp): `runner.run` returns their metrics and checks.
"""

from __future__ import annotations

import math

import numpy as np

from .geometry import rotation
from .runner import Run

# Two-sided 95 % bounds of a chi-square variable with 3 degrees of freedom: a consistent
# filter's 3-D position NEES should land inside them about 95 % of the time.
NEES_BOUNDS_3DOF = (0.216, 9.348)


def horizontal_error(run: Run) -> np.ndarray:
    return np.hypot(run.col("ex") - run.col("px"), run.col("ey") - run.col("py"))


def trajectory(run: Run, lengths=(5, 10, 20, 50)) -> dict:
    """Synchronized continuous poses. SE(3) alignment without scale, RPE by reference path length."""
    t = run.col("t")
    if len(t) < 2 or not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
        raise ValueError("need at least two increasing timestamps")

    def poses(prefix, quaternion):
        p = np.column_stack([run.col(prefix + a) for a in "xyz"])
        q = np.column_stack([run.col(quaternion + a) for a in "wxyz"])
        norm = np.linalg.norm(q, axis=1)
        if len(p) != len(t) or len(q) != len(t) or not np.isfinite(p).all() or not np.allclose(norm, 1., atol=.001):
            raise ValueError("invalid replay pose or non-unit quaternion")
        return p, np.array([rotation(row) for row in q / norm[:, None]])

    p, r = poses("p", "q")
    x, a = poses("e", "eq")
    pc, xc = p - p.mean(axis=0), x - x.mean(axis=0)
    u, _, vt = np.linalg.svd(xc.T @ pc)
    if np.linalg.det(u @ vt) < 0:
        u[:, -1] *= -1

    def rms(delta):
        return float(np.sqrt(np.sum(delta**2) / len(delta))) if len(delta) else None

    distances = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    segments = {}
    for length in lengths:
        if not np.isfinite(length) or length <= 0:
            raise ValueError("segment lengths must be positive and finite")
        end = np.searchsorted(distances, distances + length)
        end = end[end < len(t)]
        start = np.arange(len(end))
        # Relative transforms in each starting body frame, at the first sample past the distance.
        def relative(pos, rot):
            inv = rot[start].transpose(0, 2, 1)
            return (inv @ (pos[end] - pos[start])[..., None])[..., 0], inv @ rot[end]

        dp, dr = relative(p, r)
        dx, da = relative(x, a)
        cosine = (np.sum(dr * da, axis=(1, 2)) - 1.) / 2.
        segments[f"{length:g}"] = dict(count=len(end), translation_rmse_m=rms(dp-dx),
                                       rotation_rmse_deg=rms(np.degrees(np.arccos(np.clip(cosine, -1., 1.)))))
    return dict(raw_rmse_m=rms(x-p), ate_rmse_m=rms(xc @ u @ vt - pc), rpe=segments)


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
