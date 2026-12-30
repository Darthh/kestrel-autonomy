"""Reusable, freezeable sensor error profiles (JSON)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class SensorProfile:
    name: str
    rate_hz: float
    accel_noise: float
    gyro_noise: float
    accel_bias_rw: float | None  # None: the log was too short to show any drift
    gyro_bias_rw: float | None
    accel_bias_instability: float = 0.0
    gyro_bias_instability: float = 0.0
    clock_bias_s: float = 0.0
    clock_drift_ppm: float = 0.0
    frozen: bool = False
    source_sha256: str = ""
    metadata: dict = field(default_factory=dict)

    def to_scenario_overrides(self) -> list[str]:
        """Format profile as kestrel_sim --set key=value overrides. An unknown drift is left at the simulator's default."""
        keys = ("accel_noise", "gyro_noise", "accel_bias_rw", "gyro_bias_rw")
        return [f"{key}={value:.8g}" for key in keys if (value := getattr(self, key)) is not None]


def save_profile(profile: SensorProfile, path: Path, *, allow_overwrite: bool = False) -> Path:
    """Write a sensor profile JSON, refusing to overwrite a frozen file unless allowed."""
    if path.exists() and not allow_overwrite:
        existing = load_profile(path)
        if existing.frozen:
            raise PermissionError(f"sensor profile {path} is frozen")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(profile), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load_profile(path: Path) -> SensorProfile:
    data = json.loads(path.read_text(encoding="utf-8"))
    return SensorProfile(**data)
