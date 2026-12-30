"""Calibrate a frozen SensorProfile from a stationary IMU log ([t, gx, gy, gz, ax, ay, az])."""

from __future__ import annotations

import numpy as np

from .allan_variance import fit_allan_parameters, overlapping_allan_deviation
from .sensor_profiles import SensorProfile


def _drift(fits: list[dict]) -> float | None:
    """The middle axis's random walk, or None when most axes show none."""
    return float(np.median([f["random_walk"] or 0.0 for f in fits])) or None


def calibrate_stationary(imu: np.ndarray, rate_hz: float, *, name: str = "calibrated",
                         source_sha256: str = "", frozen: bool = True) -> SensorProfile:
    """Fit per-axis Allan deviation on a stationary log and return conservative per-sample noise terms."""
    arr = np.asarray(imu, dtype=float)
    if arr.ndim != 2 or arr.shape[1] < 7 or len(arr) < 64 or not np.isfinite(arr).all():
        raise ValueError("need finite [t, gx, gy, gz, ax, ay, az] array with at least 64 rows")
    dt = 1.0 / rate_hz
    gyro_fits = [fit_allan_parameters(*overlapping_allan_deviation(arr[:, c], rate_hz)) for c in (1, 2, 3)]
    accel_fits = [fit_allan_parameters(*overlapping_allan_deviation(arr[:, c], rate_hz)) for c in (4, 5, 6)]
    # Convert continuous white-noise density N (unit/sqrt(s)) to per-sample sigma N / sqrt(dt).
    gyro_noise = float(np.median([f["white_noise"] for f in gyro_fits]) / np.sqrt(dt))
    accel_noise = float(np.median([f["white_noise"] for f in accel_fits]) / np.sqrt(dt))
    return SensorProfile(
        name=name,
        rate_hz=float(rate_hz),
        accel_noise=accel_noise,
        gyro_noise=gyro_noise,
        accel_bias_rw=_drift(accel_fits),
        gyro_bias_rw=_drift(gyro_fits),
        accel_bias_instability=float(np.median([f["bias_instability"] for f in accel_fits])),
        gyro_bias_instability=float(np.median([f["bias_instability"] for f in gyro_fits])),
        frozen=frozen,
        source_sha256=source_sha256,
        metadata={"samples": int(len(arr))},
    )
