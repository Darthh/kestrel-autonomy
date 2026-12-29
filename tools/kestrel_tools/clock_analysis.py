"""Measure sensor clock offset, drift rate (ppm) and arrival jitter."""

from __future__ import annotations

import numpy as np


def analyze_clock(capture_times: np.ndarray, device_times: np.ndarray,
                  arrival_times: np.ndarray | None = None) -> dict[str, float]:
    """Fit device_time ~= capture_time + offset + drift * capture_time and summarize arrival delays."""
    cap = np.asarray(capture_times, dtype=float)
    dev = np.asarray(device_times, dtype=float)
    if cap.ndim != 1 or dev.shape != cap.shape or len(cap) < 2 or not (np.isfinite(cap).all() and np.isfinite(dev).all()):
        raise ValueError("capture_times and device_times must be finite matching 1-D arrays with >= 2 samples")
    t0 = cap[0]
    err = dev - cap
    drift, offset0 = np.polyfit(cap - t0, err, 1)
    resid = err - (offset0 + drift * (cap - t0))
    offset_at_zero = float(offset0 - drift * t0)
    out = {
        "offset_s": offset_at_zero,
        "drift_ppm": float(drift * 1e6),
        "device_jitter_s": float(np.std(resid)),
    }
    if arrival_times is not None:
        arr = np.asarray(arrival_times, dtype=float)
        if arr.shape != cap.shape or not np.isfinite(arr).all():
            raise ValueError("arrival_times must match capture_times and be finite")
        delay = arr - cap
        out.update(
            mean_delay_s=float(np.mean(delay)),
            p95_delay_s=float(np.percentile(delay, 95)),
            arrival_jitter_s=float(np.std(delay)),
        )
    return out
