"""Subprocess/Docker adapters for external VIO estimators (OpenVINS, VINS-Fusion) on sensor-only MCAP."""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from mcap.reader import make_reader


def mcap_to_euroc_csv(sensor_mcap: Path, out_dir: Path) -> Path:
    """Extract /imu and /vo from sensor-only MCAP into EuRoC-like CSV files (zero truth read)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    imu_rows, vo_rows = [], []
    with open(sensor_mcap, "rb") as f:
        for _, ch, msg in make_reader(f).iter_messages():
            payload = json.loads(msg.data)
            if ch.topic == "/imu":
                t_ns = int(round(float(payload["t"]) * 1e9))
                imu_rows.append([t_ns, *payload["gyro"], *payload["accel"]])
            elif ch.topic == "/vo":
                t_ns = int(round(float(payload["t"]) * 1e9))
                vo_rows.append([t_ns, *payload["v"]])
    with (out_dir / "imu.csv").open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(imu_rows)
    with (out_dir / "vo.csv").open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(vo_rows)
    return out_dir


def parse_tum_trajectory(path: Path) -> np.ndarray:
    """Load TUM trajectory rows: [t, x, y, z, qx, qy, qz, qw]."""
    arr = np.loadtxt(path, ndmin=2)
    if arr.shape[1] < 8:
        raise ValueError(f"invalid TUM trajectory in {path}")
    return arr[:, :8]


def make_command_adapter(name: str, cmd_template: list[str] | None = None):
    """Build a Benchmark adapter running an external binary or Docker image on sensor-only MCAP."""
    exe = cmd_template[0] if cmd_template else name

    def run_adapter(sensor_mcap: Path, scoring_json: Path) -> dict:
        if shutil.which(exe) is None:
            return {"status": "unavailable", "outcome": "unavailable",
                    "reason": f"external estimator command '{exe}' not found"}
        with tempfile.TemporaryDirectory(prefix=f"kestrel-{name}-") as tmp:
            work = Path(tmp)
            data_dir = mcap_to_euroc_csv(sensor_mcap, work / "input")
            traj_out = work / "estimate.tum"
            cmd = [tok.format(input=str(data_dir), mcap=str(sensor_mcap), out=str(traj_out))
                   for tok in (cmd_template or [exe, "{input}", "{out}"])]
            subprocess.run(cmd, check=True, timeout=300)
            est = parse_tum_trajectory(traj_out)
        # Score independently from the separate scoring file (never passed to the estimator).
        scoring = json.loads(scoring_json.read_text(encoding="utf-8"))
        truth = scoring.get("truth", {})
        if not truth.get("t"):
            return {"outcome": "completed", "ate_rmse_m": None, "endpoint_error_m": None,
                    "time_outside_bound_s": None, "recovery_time_s": None}
        tt = np.asarray(truth["t"], dtype=float)
        tp = np.column_stack([truth["px"], truth["py"], truth["pz"]])
        interp = np.column_stack([np.interp(tt, est[:, 0], est[:, c]) for c in (1, 2, 3)])
        err = np.linalg.norm(interp - tp, axis=1)
        return {
            "outcome": "completed",
            "ate_rmse_m": float(np.sqrt(np.mean(err ** 2))),
            "endpoint_error_m": float(err[-1]),
            "time_outside_bound_s": None,
            "recovery_time_s": None,
        }

    return run_adapter
