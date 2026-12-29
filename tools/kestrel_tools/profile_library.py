"""Frozen illustrative IMU SensorProfile library for common UAV hardware stacks."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .calibration import calibrate_stationary
from .sensor_profiles import SensorProfile, save_profile

# Illustrative datasheet-class noise figures (not unit-specific factory calibrations).
BUILTIN_PROFILES: dict[str, SensorProfile] = {
    "icm42688p": SensorProfile(
        name="icm42688p", rate_hz=200.0, accel_noise=0.015, gyro_noise=0.0007,
        accel_bias_rw=1.2e-4, gyro_bias_rw=1.0e-5, accel_bias_instability=2.0e-4,
        gyro_bias_instability=2.0e-5, frozen=True, metadata={"source": "datasheet_illustrative"},
    ),
    "bmi088": SensorProfile(
        name="bmi088", rate_hz=200.0, accel_noise=0.025, gyro_noise=0.0012,
        accel_bias_rw=2.0e-4, gyro_bias_rw=1.8e-5, accel_bias_instability=3.0e-4,
        gyro_bias_instability=3.5e-5, frozen=True, metadata={"source": "datasheet_illustrative"},
    ),
    "adis16448": SensorProfile(
        name="adis16448", rate_hz=200.0, accel_noise=0.018, gyro_noise=0.0009,
        accel_bias_rw=1.0e-4, gyro_bias_rw=8.0e-6, accel_bias_instability=1.5e-4,
        gyro_bias_instability=1.5e-5, frozen=True, metadata={"source": "datasheet_illustrative"},
    ),
    "vn100": SensorProfile(
        name="vn100", rate_hz=200.0, accel_noise=0.020, gyro_noise=0.0006,
        accel_bias_rw=9.0e-5, gyro_bias_rw=7.0e-6, accel_bias_instability=1.2e-4,
        gyro_bias_instability=1.2e-5, frozen=True, metadata={"source": "datasheet_illustrative"},
    ),
}


def get_profile(name: str) -> SensorProfile:
    if name not in BUILTIN_PROFILES:
        raise KeyError(f"unknown IMU profile '{name}'; choose from {sorted(BUILTIN_PROFILES)}")
    return BUILTIN_PROFILES[name]


def fit_from_prearm_csv(csv_path: Path, rate_hz: float, *, name: str = "prearm",
                        out_path: Path | None = None) -> SensorProfile:
    """Fit a frozen SensorProfile from a stationary pre-arm CSV ([t, gx, gy, gz, ax, ay, az])."""
    arr = np.loadtxt(csv_path, delimiter=",", ndmin=2)
    prof = calibrate_stationary(arr, rate_hz, name=name, frozen=True)
    if out_path is not None:
        save_profile(prof, out_path, allow_overwrite=True)
    return prof
