"""Overlapping Allan deviation and noise-parameter extraction for stationary IMU logs."""

from __future__ import annotations

import numpy as np


def overlapping_allan_deviation(data: np.ndarray, rate_hz: float, taus: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Compute overlapping Allan deviation sigma(tau) for a 1-D evenly sampled series."""
    x = np.asarray(data, dtype=float)
    if x.ndim != 1 or len(x) < 16 or not (rate_hz > 0.0) or not np.isfinite(x).all():
        raise ValueError("need a finite 1-D array with at least 16 samples and positive rate_hz")
    dt = 1.0 / rate_hz
    max_m = max(1, (len(x) - 1) // 4)
    if taus is None:
        ms = np.unique(np.geomspace(1, max_m, num=min(40, max_m)).astype(int))
    else:
        ms = np.unique(np.clip(np.rint(np.asarray(taus, dtype=float) * rate_hz).astype(int), 1, max_m))
    theta = np.concatenate(([0.0], np.cumsum(x) * dt))
    adev = np.empty(len(ms), dtype=float)
    for i, m in enumerate(ms):
        diff = theta[2 * m:] - 2.0 * theta[m:-m] + theta[:-2 * m]
        tau = m * dt
        adev[i] = np.sqrt(np.mean(diff * diff) / (2.0 * tau * tau))
    return ms * dt, adev


def fit_allan_parameters(taus: np.ndarray, adev: np.ndarray) -> dict[str, float | None]:
    """Extract white noise (N at tau=1 s), bias instability (B), and random walk (K at tau=3 s).

    The random walk is None when the curve never rises: the log is too short to show any."""
    taus = np.asarray(taus, dtype=float)
    adev = np.asarray(adev, dtype=float)
    if taus.ndim != 1 or adev.shape != taus.shape or len(taus) < 3 or np.any(taus <= 0.0) or np.any(adev < 0.0):
        raise ValueError("invalid taus/adev arrays")
    # White noise N corresponds to slope -1/2: sigma(tau) = N / sqrt(tau) -> N = sigma * sqrt(tau).
    log_t, log_a = np.log10(taus), np.log10(np.maximum(adev, 1e-18))
    slopes = np.gradient(log_a, log_t)
    n_idx = int(np.argmin(np.abs(slopes + 0.5)))
    k_idx = int(np.argmin(np.abs(slopes - 0.5)))
    white_noise = float(adev[n_idx] * np.sqrt(taus[n_idx]))
    bias_instability = float(np.min(adev) / 0.664)  # standard IEEE factor for flicker floor
    # The last points of a short log wander: pure white noise ends 1.3 times above its lowest point in 1 log of 100, hardly ever 1.5.
    rises = np.max(adev[np.argmin(adev):]) > 1.5 * np.min(adev)
    random_walk = float(adev[k_idx] * np.sqrt(3.0 / taus[k_idx])) if rises else None
    return {
        "white_noise": white_noise,
        "bias_instability": bias_instability,
        "random_walk": random_walk,
    }
