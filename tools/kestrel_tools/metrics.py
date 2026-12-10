"""Navigation and mission metrics for one run, computed from its telemetry and events."""

from __future__ import annotations

import math

import numpy as np

from .runner import Run, windows

# Two-sided 95 % bounds of a chi-square variable with 3 degrees of freedom: a consistent
# filter's 3-D position NEES should land inside them about 95 % of the time.
NEES_BOUNDS_3DOF = (0.216, 9.348)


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


def first_event(run: Run, kind: str) -> dict | None:
    return next((e for e in run.events if e["kind"] == kind), None)


def _rms(x: np.ndarray) -> float | None:
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else None


def _max(x: np.ndarray) -> float | None:
    return float(np.max(x)) if len(x) else None


def compute(run: Run) -> dict:
    t = run.col("t")
    err = horizontal_error(run)
    sigma = horizontal_sigma(run)
    gps = run.col("gps") > 0.5
    nees = position_nees(run)
    lo, hi = NEES_BOUNDS_3DOF
    yaw_err = np.degrees(np.angle(np.exp(1j * (run.col("eyaw") - run.col("yaw")))))

    in_glitch = np.zeros_like(t, dtype=bool)
    for start, end in windows(run.config, "gps_glitches"):
        in_glitch |= (t >= start) & (t < end)

    airborne = -run.col("pz") > 2.0
    wind_err = np.hypot(run.col("wn") - run.col("twn"), run.col("we") - run.col("twe"))[airborne] if "wn" in run.telemetry else np.array([])
    spoof_detected = first_event(run, "gps_spoof_detected")
    spoof_windows = windows(run.config, "gps_spoofs")
    imu_fault = first_event(run, "imu_fault")
    gyro_windows = windows(run.config, "gyro_stuck")

    rth = first_event(run, "rth")
    rth_time = rth["t"] if rth else None
    link_lost = first_event(run, "link_lost")
    vo_lost = first_event(run, "vo_lost")

    return {
        "outcome": run.summary["outcome"],
        "end_time": float(run.summary["end_time"]),
        "rmse_h": _rms(err),
        "rmse_h_gps": _rms(err[gps]),
        "max_err": _max(err),
        "max_err_denied": _max(err[~gps]),
        "max_err_glitch": _max(err[in_glitch]),
        "max_err_v": _max(np.abs(run.col("ez") - run.col("pz"))),
        "yaw_max_err_deg": _max(np.abs(yaw_err)),
        "wind_rmse": _rms(wind_err[-600:]),  # last 60 s airborne, after the estimate has settled
        "spoof_detect_delay": spoof_detected["t"] - spoof_windows[0][0] if spoof_detected and spoof_windows else None,
        "imu_fault_delay": imu_fault["t"] - gyro_windows[0][0] if imu_fault and gyro_windows else None,
        "event_kinds": sorted({e["kind"] for e in run.events}),
        "max_sigma_h": _max(sigma),
        "nees_mean": float(np.mean(nees)),
        "nees_in_bounds": float(np.mean((nees > lo) & (nees < hi))),
        "within_3sigma": float(np.mean(err <= 3.0 * sigma)),
        "yaw_rmse_deg": _rms(yaw_err),
        "landing_error": float(np.hypot(run.col("px")[-1], run.col("py")[-1])),
        "landing_sigma": float(sigma[-1]),
        "max_range": _max(np.hypot(run.col("px"), run.col("py"))),
        "fence_radius": float(run.summary["fence_radius"]),
        "min_battery": float(np.min(run.col("battery"))),
        "rth_reason": rth["detail"].split(":")[0] if rth else None,
        "rth_time": rth_time,
        "rth_after_link_loss": rth_time - link_lost["t"] if rth and link_lost else None,
        "rth_after_vo_loss": rth_time - vo_lost["t"] if rth and vo_lost else None,
        "gps_rejections": sum(e["kind"] == "gps_rejected" for e in run.events),
        "waypoints_reached": sum(e["kind"] == "waypoint" for e in run.events),
        "waypoints_total": len(run.summary["waypoints"]),
    }
