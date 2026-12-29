"""Adaptive minimum-perturbation failure search (bisection) emitting a regression .cfg."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

from . import metrics, runner


def _run_fails(sim: Path, cfg_path: Path, seed: int, overrides: list[str], max_error_m: float, out_dir: Path) -> bool:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(sim), str(cfg_path), "--seed", str(seed), "--out", str(out_dir)]
    for ov in overrides:
        cmd.extend(["--set", ov])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, env=runner.ENVIRONMENT)
    run = runner.load_run(out_dir)
    peak = float(np.max(metrics.horizontal_error(run))) if len(run.telemetry.get("t", [])) else float("inf")
    return run.summary["outcome"] != "completed" or peak > max_error_m


def find_min_failure(scenario: str, param: str, lo: float, hi: float, out_dir: Path, *,
                     seed: int = 1, max_error_m: float = 15.0, steps: int = 6,
                     base_overrides: tuple[str, ...] = (), sim_bin: Path | None = None) -> dict:
    """Bisect `param` on [lo, hi] to find the smallest perturbation triggering a failure."""
    sim = sim_bin or runner.find_sim("kestrel_sim")
    cfg_path = runner.scenario_path(scenario)
    out_dir.mkdir(parents=True, exist_ok=True)
    fails_hi = _run_fails(sim, cfg_path, seed, [*base_overrides, f"{param}={hi:.6g}"], max_error_m, out_dir / "probe_hi")
    if not fails_hi:
        res = {"found": False, "scenario": scenario, "param": param, "lo": lo, "hi": hi, "threshold": None}
        (out_dir / "min_failure.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        return res
    a, b = lo, hi
    for step in range(steps):
        mid = 0.5 * (a + b)
        if _run_fails(sim, cfg_path, seed, [*base_overrides, f"{param}={mid:.6g}"], max_error_m, out_dir / f"step_{step}"):
            b = mid
        else:
            a = mid
    base_text = cfg_path.read_text(encoding="utf-8")
    reg_cfg = out_dir / f"regression_{scenario}_{param}.cfg"
    extra = "\n".join([*base_overrides, f"{param} = {b:.6g}"])
    reg_cfg.write_text(base_text.rstrip() + "\n\n# Auto-generated minimum-perturbation failure\n" + extra + "\n", encoding="utf-8")
    res = {"found": True, "scenario": scenario, "param": param, "seed": seed,
           "threshold": b, "lower_pass": a, "regression_cfg": str(reg_cfg)}
    (out_dir / "min_failure.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return res
