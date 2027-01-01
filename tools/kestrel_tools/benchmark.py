"""Versioned navigation benchmark SDK for Kestrel and external estimators.

    from kestrel_tools.benchmark import Benchmark
    suite = Benchmark(scenario="urban_canyon", seeds=30, gps_available=False)
    for name in ("kestrel_eskf", "kestrel_iekf", "openvins", "vins_fusion"):
        suite.add_estimator(name)
    suite.run().generate_report()
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

import numpy as np

from . import mcap_export, metrics, runner

SCHEMA_VERSION = "kestrel-benchmark-v1"
SCENARIO_ALIASES = {
    "urban_canyon": "env_high_rise",
    "urban_street": "env_high_rise",
    "dark_tunnel": "env_railway_tunnel",
    "coastal_flight": "env_coastal_fog",
    "moving_deck": "env_offshore_platform",
}
BUILTIN_FILTERS = {
    "kestrel_eskf": "eskf",
    "kestrel_ieskf": "ieskf",
    "kestrel_ukf": "ukf",
    "kestrel_iekf": "iekf",
}
# Two-sided 95 % quantiles of Student's t for 1 to 30 degrees of freedom; above that 1.96 + 2.4 / dof is as good.
T_95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)
# For Linux, where a program's ru_maxrss starts at the size of whoever started it, here Python. A shell turns into the
# simulator instead (exec), while a second one notes the simulator's own peak in the file $0 for as long as it runs.
NOTE_PEAK = '(while sleep 0.02 && grep VmHWM /proc/$$/status; do :; done) > "$0" 2> /dev/null & exec "$@"'


def _classify_outcome(run: runner.Run) -> str:
    outcome = run.summary["outcome"]
    # A flight with mission_end = hold reaches its last waypoint and hovers there until the time is up.
    if outcome == "completed" or (outcome == "timeout" and any(e["kind"] == "holding" for e in run.events)):
        return "completed"
    if outcome.startswith("rth"):
        return "safe_return"
    if outcome == "crashed":
        return "collision"
    if outcome in ("diverged", "external_timeout"):
        return "tracking_loss"
    if outcome == "emergency_land":
        return "emergency_land"
    return "timeout"


def score_run(run: runner.Run, *, recovery_tol_m: float = 5.0, recovery_dwell_s: float = 2.0,
              wall_s: float = 0.0, peak_mem_mb: float | None = None) -> dict:
    """Compute Accuracy, Reliability, Mission Outcome and Compute Cost for one run."""
    tel = run.telemetry
    t = tel["t"]
    pos = np.column_stack([tel["px"], tel["py"], tel["pz"]])
    est = np.column_stack([tel["ex"], tel["ey"], tel["ez"]])
    err_3d = np.linalg.norm(est - pos, axis=1)
    err_h = np.linalg.norm(est[:, :2] - pos[:, :2], axis=1)
    sig_h = np.sqrt(np.maximum(0.0, 0.5 * (tel["pxx"] + tel["pyy"])))
    dt = float(np.median(np.diff(t))) if len(t) > 1 else 0.1
    path_len = float(np.sum(np.linalg.norm(np.diff(pos, axis=0), axis=1))) if len(pos) > 1 else 0.0
    rpe = float(np.sqrt(np.mean(np.sum(np.diff(est - pos, axis=0) ** 2, axis=1)))) if len(pos) > 1 else 0.0

    invalid = err_h > recovery_tol_m
    bad_idx = np.flatnonzero(invalid)
    time_to_loss = float(t[bad_idx[0]] - t[0]) if len(bad_idx) else None
    time_without_valid = float(np.sum(invalid) * dt)
    recovery_time = None
    if len(bad_idx):
        dwell_n = max(1, int(round(recovery_dwell_s / dt)))
        for idx in range(int(bad_idx[0]) + 1, len(invalid) - dwell_n + 1):
            if not np.any(invalid[idx: idx + dwell_n]):
                recovery_time = float(t[idx] - t[int(bad_idx[0])])
                break
    jumps = np.linalg.norm(np.diff(est, axis=0), axis=1) if len(est) > 1 else np.zeros(1)
    outside_bound_s = float(np.sum(err_h > metrics.CHI2_95_2D * sig_h) * dt)
    end_t = float(run.summary.get("end_time", t[-1] - t[0] if len(t) else 0.0))

    out = {
        "outcome_raw": run.summary["outcome"],
        "outcome": _classify_outcome(run),
        "ate_rmse_m": float(np.sqrt(np.mean(err_3d ** 2))) if len(err_3d) else float("nan"),
        "rpe_rmse_m": rpe,
        "endpoint_error_m": float(err_3d[-1]) if len(err_3d) else float("nan"),
        "global_drift_m": float(err_h[-1]) if len(err_h) else float("nan"),
        "drift_per_100m": float(100.0 * err_3d[-1] / path_len) if path_len > 1.0 else None,
        "time_to_loss_s": time_to_loss,
        "time_without_valid_s": time_without_valid,
        "recovery_time_s": recovery_time,
        "peak_jump_m": float(np.max(jumps)) if len(jumps) else 0.0,
        "time_outside_bound_s": outside_bound_s,
        "cpu_ms_per_frame": float(1000.0 * wall_s / max(1, len(t))),
        "peak_memory_mb": peak_mem_mb,
        "real_time_factor": float(end_t / wall_s) if wall_s > 0.0 else None,
    }
    total = run.summary.get("waypoints_total", len(run.summary.get("waypoints", [])))
    reached = run.summary.get("waypoints_reached", sum(e["kind"] == "waypoint" for e in run.events))
    out["waypoint_coverage"] = min(1., reached / total) if total else None
    out["landing_error_m"] = run.summary.get("landing_error") if out["outcome"] in ("completed", "safe_return") else None
    if "ship" in run.summary:
        ship = run.summary["ship"]
        out.update(
            deck_relative_error_m=ship.get("deck_relative_error"),
            deck_fixes_refused=ship.get("fixes_refused"),
            battery_on_return=ship.get("battery_on_return"),
        )
    return out


def _mean_ci95(values: list[float]) -> dict[str, float | None]:
    clean = [v for v in values if v is not None and np.isfinite(v)]
    if not clean:
        return {"mean": None, "ci95_low": None, "ci95_high": None, "n": 0}
    mean, dof = float(np.mean(clean)), len(clean) - 1
    if dof == 0:  # one flight says nothing about the spread
        return {"mean": mean, "ci95_low": None, "ci95_high": None, "n": 1}
    t95 = T_95[dof - 1] if dof <= len(T_95) else 1.96 + 2.4 / dof
    half = float(t95 * np.std(clean, ddof=1) / np.sqrt(len(clean)))
    return {"mean": mean, "ci95_low": mean - half, "ci95_high": mean + half, "n": len(clean)}


@dataclass
class BenchmarkResult:
    manifest: dict
    rows: list[dict]
    summary: dict[str, dict] = field(default_factory=dict)

    def generate_report(self, out_dir: Path | str = "runs/benchmark") -> Path:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "benchmark.json").write_text(
            json.dumps({"manifest": self.manifest, "summary": self.summary, "runs": self.rows}, indent=2) + "\n",
            encoding="utf-8",
        )
        lines = [
            f"# Kestrel Benchmark Report ({self.manifest['schema_version']})",
            "",
            f"- Scenario: `{self.manifest['scenario']}` (`{self.manifest['resolved_scenario']}`)",
            f"- Track: `{self.manifest['track']}` | GPS available: `{self.manifest['gps_available']}`",
            f"- Seeds: {len(self.manifest['seeds'])} | Commit: `{self.manifest['git_commit']}`",
            "",
            "| Estimator | Status | Runs | Completed | ATE RMSE (m) | Endpoint (m) | Outside 95% (s) |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for name, s in self.summary.items():
            ate = f"{s['ate_rmse_m']['mean']:.2f}" if s["ate_rmse_m"]["mean"] is not None else "n/a"
            ep = f"{s['endpoint_error_m']['mean']:.2f}" if s["endpoint_error_m"]["mean"] is not None else "n/a"
            oob = f"{s['time_outside_bound_s']['mean']:.2f}" if s["time_outside_bound_s"]["mean"] is not None else "n/a"
            status = s["status"] + (f" ({s['failed_runs']} failed)" if s["failed_runs"] else "")
            lines.append(f"| {name} | {status} | {s['total_runs']} | {s['outcomes'].get('completed', 0)}/{s['total_runs']} | {ate} | {ep} | {oob} |")
        if any(s["replay_coverage"]["n"] for s in self.summary.values()):
            lines.extend(["", "## Shared replay and independent flights", "",
                          "| Estimator | Replay RMS (m) | Replay coverage | Waypoints reached | Time beyond tolerance (s) | Landing error (m) |",
                          "| --- | ---: | ---: | ---: | ---: | ---: |"])
            for name, s in self.summary.items():
                values = []
                for field in ("replay_rmse_m", "replay_coverage", "waypoint_coverage", "time_without_valid_s", "landing_error_m"):
                    value = s[field]["mean"]
                    fmt = ".1%" if field.endswith("coverage") else ".2f"
                    values.append("n/a" if value is None else format(value, fmt))
                lines.append(f"| {name} | " + " | ".join(values) + " |")
        (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return out


class Benchmark:
    """Paired-seed benchmark suite supporting closed-loop and sensor-only replay tracks."""

    def __init__(self, scenario: str = "urban_canyon", seeds: int | Iterable[int] = 30, *,
                 gps_available: bool = False, track: str = "closed_loop",
                 initial_pose_supplied: bool = True,
                 duration: float | None = None, sim_bin: Path | None = None,
                 rendering_mode: str = "headless_cpu",
                 recovery_tol_m: float = 5.0, recovery_dwell_s: float = 2.0,
                 holdout_sites: tuple[str, ...] = (), holdout_sensors: tuple[str, ...] = (),
                 overrides: tuple[str, ...] = (),
                 sensor_samples: Callable[[runner.Run], dict] | None = None):
        if track not in ("closed_loop", "sensor_replay"):
            raise ValueError("track must be 'closed_loop' or 'sensor_replay'")
        if track == "sensor_replay" and sensor_samples is None:
            raise ValueError("track='sensor_replay' needs raw sensor samples: pass "
                             "sensor_samples, a function from a run to export_sensor_only's imu_samples, vo_samples and gnss_obs")
        self.scenario = scenario
        self.resolved = SCENARIO_ALIASES.get(scenario, scenario)
        self.seeds = list(range(1, seeds + 1)) if isinstance(seeds, int) else [int(s) for s in seeds]
        self.gps_available = gps_available
        self.track = track
        self.initial_pose_supplied = initial_pose_supplied
        self.duration = duration
        self.sim_bin = sim_bin
        self.rendering_mode = rendering_mode
        self.recovery_tol_m = recovery_tol_m
        self.recovery_dwell_s = recovery_dwell_s
        self.holdout_sites = list(holdout_sites)
        self.holdout_sensors = list(holdout_sensors)
        self.overrides = overrides
        self.sensor_samples = sensor_samples
        self._estimators: list[tuple[str, Callable | None]] = []
        self._controllers: dict[str, Callable] = {}

    def add_controller(self, name: str, factory: Callable) -> "Benchmark":
        """Each factory(home_ned) builds a fresh estimator for replay and again for flight."""
        if self.track != "closed_loop" or not self.initial_pose_supplied or self.gps_available:
            raise ValueError("controllers require a GPS-denied closed loop and a surveyed launch pad")
        if name in BUILTIN_FILTERS or any(n == name for n, _ in self._estimators) or not callable(factory):
            raise ValueError("provide a unique controller name and a callable factory")
        self._controllers[name] = factory
        return self.add_estimator(name)

    def add_estimator(self, name: str, adapter: Callable[[Path, Path], dict] | None = None) -> "Benchmark":
        self._estimators.append((name, adapter))
        return self

    def _base_overrides(self) -> list[str]:
        ov = list(self.overrides)
        if self.duration is not None:
            ov.append(f"duration={self.duration}")
        if not self.gps_available:
            ov.append(f"gps_outages=0-{runner.scenario_config(self.resolved, tuple(ov)).get('duration', 600)}")
        return ov

    def _fly(self, sim: Path, seed: int, out: Path, overrides: tuple[str, ...]) -> tuple[runner.Run, float, float | None]:
        """A flight, how long the simulator took (s), and its peak memory (MB), or None where that cannot be measured."""
        out.mkdir(parents=True, exist_ok=True)
        cmd = runner._sim_cmd(self.resolved, out, overrides, sim) + ["--seed", str(seed)]
        peak = out / "peak_memory"
        if sys.platform == "linux":
            cmd = ["sh", "-c", NOTE_PEAK, str(peak), *cmd]
        start = time.perf_counter()
        runner._execute(cmd, self.resolved, seed)
        wall = time.perf_counter() - start
        notes = peak.read_text(encoding="utf-8").split() if peak.is_file() else []  # lines of "VmHWM: 12345 kB"
        return runner.load_run(out, self.resolved, overrides), wall, int(notes[-2]) / 1024.0 if notes else None

    def run(self) -> BenchmarkResult:
        if not self._estimators:
            raise ValueError("add at least one estimator before calling run()")
        for name, adapter in self._estimators:
            if self.track == "sensor_replay" and name in BUILTIN_FILTERS:
                raise ValueError(
                    f"built-in estimator '{name}' runs closed-loop and cannot use track='sensor_replay'; "
                    "use track='closed_loop' or pass an MCAP adapter"
                )
            if self.track != "sensor_replay" and adapter is not None:
                raise ValueError(f"external adapter '{name}' requires track='sensor_replay'")
        sim = self.sim_bin or runner.find_sim("kestrel_sim")
        cfg_path = runner.scenario_path(self.resolved)
        cfg_sha = hashlib.sha256(cfg_path.read_bytes()).hexdigest() if cfg_path.is_file() else ""
        base_ov = self._base_overrides()
        rows: list[dict] = []
        input_hashes: dict[str, str] = {}

        with tempfile.TemporaryDirectory(prefix="kestrel-bench-") as tmp:
            tmp_path = Path(tmp)
            replay_packets: dict[int, tuple[Path, Path]] = {}

            def packet(seed: int) -> tuple[Path, Path]:
                """One truth-free MCAP per seed, so every estimator gets identical bytes, and the truth to score it by."""
                if seed not in replay_packets:
                    base_dir = tmp_path / "packets" / str(seed)
                    base_run, _, _ = self._fly(sim, seed, base_dir, (*base_ov, "filter=eskf"))
                    mcap_path, scoring_path = base_dir / "sensors.mcap", base_dir / "scoring.json"
                    mcap_export.export_sensor_only(base_run, mcap_path, scoring_path, **self.sensor_samples(base_run))
                    input_hashes[str(seed)] = hashlib.sha256(mcap_path.read_bytes()).hexdigest()
                    replay_packets[seed] = (mcap_path, scoring_path)
                return replay_packets[seed]

            recordings = {}
            for name, adapter in self._estimators:
                if name not in BUILTIN_FILTERS and name not in self._controllers and adapter is None:
                    missing = f"external estimator '{name}' binary not installed" if shutil.which(name) is None else f"provide an adapter callable for '{name}'"
                    rows.append({"estimator": name, "seed": None, "status": "unavailable", "outcome": "unavailable", "reason": missing})
                    continue
                for seed in self.seeds:
                    try:
                        if name in self._controllers:
                            from . import closed_loop
                            cfg = runner.scenario_config(self.resolved, tuple(base_ov))
                            runner._decode_photo(self.resolved, tuple(base_ov))
                            if seed not in recordings:
                                recordings[seed] = closed_loop.record(cfg, seed)
                            result = closed_loop.evaluate(self.resolved, cfg, seed, self._controllers[name], recordings[seed],
                                                          self.recovery_tol_m, self.recovery_dwell_s)
                        elif adapter is not None:
                            result = dict(adapter(*packet(seed)))
                        else:
                            run, wall, peak = self._fly(sim, seed, tmp_path / name / str(seed), (*base_ov, f"filter={BUILTIN_FILTERS[name]}"))
                            result = score_run(run, recovery_tol_m=self.recovery_tol_m, recovery_dwell_s=self.recovery_dwell_s,
                                               wall_s=wall, peak_mem_mb=peak)
                    except Exception as e:  # an adapter is anyone's code, and one failure must not cost the other flights
                        result = {"status": "failed", "outcome": "failed", "reason": f"{type(e).__name__}: {e}"}
                    rows.append({"estimator": name, "seed": seed, "status": "ok",
                                 "input_sha256": input_hashes.get(str(seed), cfg_sha), **result})

        summary: dict[str, dict] = {}
        for name, _ in self._estimators:
            mine = [r for r in rows if r["estimator"] == name]
            ok_rows = [r for r in mine if r["status"] == "ok"]
            failed = sum(r["status"] == "failed" for r in mine)
            outcomes: dict[str, int] = {}
            for r in ok_rows:
                outcomes[r.get("outcome")] = outcomes.get(r.get("outcome"), 0) + 1
            summary[name] = {
                "status": "ok" if ok_rows else "failed" if failed else "unavailable",
                "total_runs": len(ok_rows),
                "failed_runs": failed,
                "outcomes": outcomes,
                **{key: _mean_ci95([r.get(key) for r in ok_rows]) for key in
                   ("replay_rmse_m", "replay_coverage", "waypoint_coverage", "landing_error_m", "time_without_valid_s")},
                "ate_rmse_m": _mean_ci95([r.get("ate_rmse_m") for r in ok_rows]),
                "endpoint_error_m": _mean_ci95([r.get("endpoint_error_m") for r in ok_rows]),
                "time_outside_bound_s": _mean_ci95([r.get("time_outside_bound_s") for r in ok_rows]),
                "recovery_time_s": _mean_ci95([r.get("recovery_time_s") for r in ok_rows]),
            }

        manifest = {
            "schema_version": SCHEMA_VERSION,
            "scenario": self.scenario,
            "resolved_scenario": self.resolved,
            "scenario_sha256": cfg_sha,
            "track": self.track,
            "gps_available": self.gps_available,
            "initial_pose_supplied": self.initial_pose_supplied,
            "seeds": self.seeds,
            "rendering_mode": self.rendering_mode,
            "recovery_tol_m": self.recovery_tol_m,
            "recovery_dwell_s": self.recovery_dwell_s,
            "holdout_sites": self.holdout_sites,
            "holdout_sensors": self.holdout_sensors,
            "hardware": platform.machine(),
            "python_version": platform.python_version(),
            "git_commit": runner.git_commit(),
            "input_hashes": input_hashes,
        }
        return BenchmarkResult(manifest=manifest, rows=rows, summary=summary)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the versioned Kestrel navigation benchmark.")
    parser.add_argument("--scenario", default="urban_canyon")
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--track", choices=("closed_loop", "sensor_replay"), default="closed_loop")
    parser.add_argument("--gps-available", action="store_true")
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--estimators", default="kestrel_eskf,kestrel_iekf,openvins,vins_fusion")
    parser.add_argument("--out", type=Path, default=Path("runs/benchmark"))
    args = parser.parse_args(argv)
    try:
        suite = Benchmark(scenario=args.scenario, seeds=args.seeds, gps_available=args.gps_available,
                          track=args.track, duration=args.duration)
    except ValueError as e:
        parser.error(str(e))
    for name in (n.strip() for n in args.estimators.split(",") if n.strip()):
        if name == "visual_inertial":
            from .closed_loop import VisualInertial
            suite.add_controller(name, VisualInertial)
        else:
            suite.add_estimator(name)
    result = suite.run()
    out = result.generate_report(args.out)
    print(f"wrote {out / 'benchmark.json'} and {out / 'report.md'}")
    failed = [r for r in result.rows if r["status"] == "failed"]
    for r in failed:
        print(f"{r['estimator']} seed {r['seed']}: {r['reason']}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
