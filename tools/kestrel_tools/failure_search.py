"""Automatic failure search: vary disturbances, delays and skies; save reproducible failures."""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import subprocess
from pathlib import Path

import numpy as np

from . import metrics, runner


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(runner.ROOT), "rev-parse", "--short", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sample_overrides(rng: np.random.Generator, scenario_config: dict[str, str]) -> tuple[str, ...]:
    """Draw a reproducible perturbation bundle respecting scenario capabilities."""
    items = [
        f"wind_speed={rng.uniform(0.0, 12.0):.2f}",
        f"wind_from={rng.uniform(0.0, 360.0):.1f}",
        f"light={rng.uniform(0.15, 1.0):.2f}",
        f"sensor_mismatch=1",
        f"truth_vo_bias_sigma={rng.uniform(0.05, 0.8):.3f}",
        f"timing_model=1",
        f"cpu_delay={rng.uniform(0.0, 0.08):.4f}",
        f"device_clock_drift={rng.uniform(-0.002, 0.002):.6f}",
    ]
    if scenario_config.get("gnss_pseudorange", "0") != "0":
        items.append(f"gnss_sky_seed={int(rng.integers(1, 10000))}")
    if "elevation_grid" not in scenario_config and scenario_config.get("ship", "0") == "0":
        items.append(f"terrain_amplitude={rng.uniform(0.0, 20.0):.2f}")
    return tuple(items)


def search_failures(scenario: str, out_dir: Path, *, trials: int = 8, master_seed: int = 1,
                    max_error_m: float = 20.0, sim_bin: Path | None = None) -> dict:
    """Run randomized perturbations and persist every failing run with hashes and a repro script."""
    out_dir.mkdir(parents=True, exist_ok=True)
    failures_dir = out_dir / "failures"
    cfg_path = runner.scenario_path(scenario)
    base_cfg = runner.scenario_config(scenario)
    rng = np.random.default_rng(master_seed)
    commit = _git_commit()
    cfg_hash = _sha256(cfg_path) if cfg_path.is_file() else ""
    saved = []

    for trial in range(1, trials + 1):
        seed = int(rng.integers(1, 1_000_000))
        overrides = sample_overrides(rng, base_cfg)
        run_dir = out_dir / "runs" / f"trial_{trial}"
        run_dir.mkdir(parents=True, exist_ok=True)
        sim = sim_bin or runner.find_sim("kestrel_sim")
        cmd = [str(sim), str(cfg_path), "--seed", str(seed), "--out", str(run_dir)]
        for ov in overrides:
            cmd.extend(["--set", ov])
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, env=runner.ENVIRONMENT)
        run = runner.load_run(run_dir, scenario=scenario, overrides=overrides)
        peak_err = float(np.max(metrics.horizontal_error(run))) if len(run.telemetry.get("t", [])) else float("inf")
        failed = run.summary["outcome"] != "completed" or peak_err > max_error_m
        if failed:
            case_dir = failures_dir / f"trial_{trial}_seed_{seed}"
            case_dir.mkdir(parents=True, exist_ok=True)
            manifest = {
                "scenario": scenario,
                "seed": seed,
                "outcome": run.summary["outcome"],
                "peak_horizontal_error_m": peak_err,
                "max_error_limit_m": max_error_m,
                "overrides": list(overrides),
                "scenario_sha256": cfg_hash,
                "telemetry_sha256": _sha256(run_dir / "telemetry.csv"),
                "build_commit": commit,
            }
            (case_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            (case_dir / "telemetry.csv").write_bytes((run_dir / "telemetry.csv").read_bytes())
            replay_cmd = [str(sim), str(cfg_path), "--seed", str(seed), "--out", str(case_dir / "replay")]
            for ov in overrides:
                replay_cmd.extend(["--set", ov])
            (case_dir / "repro.sh").write_text(f"#!/usr/bin/env sh\n{shlex.join(replay_cmd)}\n", encoding="utf-8")
            saved.append(manifest)

    report = {"scenario": scenario, "trials": trials, "master_seed": master_seed,
              "build_commit": commit, "failures": saved}
    (out_dir / "failure_search.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search for failing seeds and save reproducible cases.")
    parser.add_argument("--scenario", default="nominal")
    parser.add_argument("--trials", type=int, default=8)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--max-error", type=float, default=20.0)
    parser.add_argument("--out", type=Path, default=Path("runs/failure_search"))
    args = parser.parse_args(argv)
    report = search_failures(args.scenario, args.out, trials=args.trials, master_seed=args.seed, max_error_m=args.max_error)
    print(f"{len(report['failures'])}/{report['trials']} trials failed; saved to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
