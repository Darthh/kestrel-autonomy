"""Compare synthetic IMU residuals and Allan curves against recorded flights."""

from __future__ import annotations

import numpy as np

from .allan_variance import overlapping_allan_deviation


def _noise(samples: np.ndarray) -> float:
    """Standard deviation, each axis about its own mean: gravity lies on one of them."""
    return float(np.sqrt(np.mean(np.var(samples, axis=0))))


def identify_noise(recorded_imu: np.ndarray, synthetic_imu: np.ndarray, rate_hz: float) -> dict[str, float]:
    """Compare recorded vs synthetic [t, gx, gy, gz, ax, ay, az] distributions across time scales."""
    rec = np.asarray(recorded_imu, dtype=float)
    syn = np.asarray(synthetic_imu, dtype=float)
    if rec.ndim != 2 or syn.ndim != 2 or rec.shape[1] < 7 or syn.shape[1] < 7:
        raise ValueError("expected [t, gx, gy, gz, ax, ay, az] arrays")
    n = min(len(rec), len(syn))
    gyro_rec_std = _noise(rec[:, 1:4])
    gyro_syn_std = _noise(syn[:, 1:4])
    accel_rec_std = _noise(rec[:, 4:7])
    accel_syn_std = _noise(syn[:, 4:7])
    taus_r, adev_r = overlapping_allan_deviation(rec[:n, 1], rate_hz)
    taus_s, adev_s = overlapping_allan_deviation(syn[:n, 1], rate_hz, taus=taus_r)
    log_rmse = float(np.sqrt(np.mean((np.log10(np.maximum(adev_r, 1e-18)) - np.log10(np.maximum(adev_s, 1e-18))) ** 2)))
    residual_rms = float(np.sqrt(np.mean((rec[:n, 1:7] - syn[:n, 1:7]) ** 2)))
    return {
        "adev_log_rmse": log_rmse,
        "gyro_std_ratio": gyro_syn_std / max(gyro_rec_std, 1e-12),
        "accel_std_ratio": accel_syn_std / max(accel_rec_std, 1e-12),
        "residual_rms": residual_rms,
    }
