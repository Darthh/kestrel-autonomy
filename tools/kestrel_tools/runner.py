"""Run the kestrel_sim binary and load what it writes."""

from __future__ import annotations

import csv
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = ROOT / "scenarios"
TEXT_COLUMNS = {"mode", "behavior"}


def find_sim() -> Path:
    """The simulator binary: $KESTREL_SIM, else build/kestrel_sim[.exe]."""
    if env := os.environ.get("KESTREL_SIM"):
        return Path(env)
    for name in ("kestrel_sim", "kestrel_sim.exe"):
        if (ROOT / "build" / name).exists():
            return ROOT / "build" / name
    raise FileNotFoundError(
        "kestrel_sim not found. Build it with `cmake -B build && cmake --build build --config Release` "
        "or point KESTREL_SIM at the binary."
    )


def scenario_names() -> list[str]:
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.cfg"))


def scenario_config(name: str) -> dict[str, str]:
    """A scenario file's key/value pairs, parsed with the same rules as the C++ side."""
    config: dict[str, str] = {}
    for line in (SCENARIO_DIR / f"{name}.cfg").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            key, _, value = line.partition("=")
            config[key.strip()] = value.strip()
    return config


def windows(config: dict[str, str], key: str) -> list[tuple[float, float]]:
    """'60-300, 400-420' -> [(60, 300), (400, 420)]."""
    spec = config.get(key, "")
    if not spec or spec == "none":
        return []
    out = []
    for item in spec.split(","):
        start, _, end = item.strip().partition("-")
        out.append((float(start), float(end)))
    return out


@dataclass
class Run:
    scenario: str
    seed: int
    summary: dict
    telemetry: dict[str, np.ndarray]
    events: list[dict]
    config: dict[str, str]

    def col(self, name: str) -> np.ndarray:
        return self.telemetry[name]


def load_run(directory: Path, scenario: str) -> Run:
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    with open(directory / "telemetry.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    telemetry = {
        key: np.array([r[key] for r in rows]) if key in TEXT_COLUMNS else np.array([float(r[key]) for r in rows])
        for key in rows[0]
    }
    with open(directory / "events.csv", newline="", encoding="utf-8") as f:
        events = [{"t": float(r["t"]), "kind": r["kind"], "detail": r["detail"]} for r in csv.DictReader(f)]
    return Run(scenario, int(summary["seed"]), summary, telemetry, events, scenario_config(scenario))


def run(scenario: str, seed: int, out_root: Path, overrides: tuple[str, ...] = ()) -> Run:
    out = Path(out_root) / scenario / str(seed)
    cmd = [str(find_sim()), str(SCENARIO_DIR / f"{scenario}.cfg"), "--seed", str(seed), "--out", str(out)]
    for override in overrides:
        cmd += ["--set", override]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"kestrel_sim failed for {scenario} seed {seed}: {proc.stderr.strip()}")
    return load_run(out, scenario)


def run_many(scenarios: list[str], seeds, out_root: Path, workers: int | None = None) -> list[Run]:
    """Every scenario x seed, in parallel (each run is its own process)."""
    jobs = [(name, seed) for name in scenarios for seed in seeds]
    with ThreadPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        return list(pool.map(lambda job: run(job[0], job[1], out_root), jobs))
