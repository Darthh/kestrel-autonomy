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

from kestrel_tools import atlas

ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = ROOT / "scenarios"
TEXT_COLUMNS = {"mode", "behavior"}


class InvalidScenario(RuntimeError):
    """The simulator rejected the scenario before starting a run."""


def _execute(cmd: list[str], scenario: str, seed: int) -> None:
    label = f"{Path(cmd[0]).stem} failed for {scenario} seed {seed}"
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{label}: timed out after {exc.timeout} s") from exc
    if proc.returncode:
        error = InvalidScenario if proc.returncode == 2 else RuntimeError
        raise error(f"{label} (exit {proc.returncode}): {proc.stderr.strip()}")


def find_sim(binary: str = "kestrel_sim") -> Path:
    """A simulator binary: $KESTREL_SIM's folder, else build/. kestrel_swarm sits beside kestrel_sim."""
    folders = [Path(os.environ["KESTREL_SIM"]).parent] if os.environ.get("KESTREL_SIM") else []
    for folder in folders + [ROOT / "build"]:
        for name in (binary, binary + ".exe"):
            if (folder / name).exists():
                return folder / name
    raise FileNotFoundError(
        f"{binary} not found. Build it with `cmake -B build && cmake --build build --config Release` "
        "or point KESTREL_SIM at kestrel_sim inside the build folder."
    )


def _agents(name: str) -> int:
    return int(float(scenario_config(name).get("agents", "1")))


def scenario_names() -> list[str]:
    """Single-vehicle scenarios (run with kestrel_sim)."""
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.cfg") if _agents(p.stem) == 1)


def swarm_names() -> list[str]:
    """Multi-vehicle scenarios (run with kestrel_swarm)."""
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.cfg") if _agents(p.stem) > 1)


def scenario_path(name: str) -> Path:
    """A scenario by name (scenarios/<name>.cfg), or any .cfg file by path."""
    return Path(name) if name.endswith(".cfg") else SCENARIO_DIR / f"{name}.cfg"


def scenario_config(name: str) -> dict[str, str]:
    """A scenario file's key/value pairs, parsed with the same rules as the C++ side."""
    config: dict[str, str] = {}
    for line in scenario_path(name).read_text(encoding="utf-8").splitlines():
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
    """One kestrel_sim run. Overrides (key=value) also apply to the config the metrics read."""
    out = Path(out_root) / scenario_path(scenario).stem / str(seed)
    cmd = [str(find_sim("kestrel_sim")), str(scenario_path(scenario)), "--seed", str(seed), "--out", str(out)]
    source = scenario_config(scenario).get("map_source", "")
    for override in overrides:
        cmd += ["--set", override]
        key, _, value = override.partition("=")
        source = value.strip() if key.strip() == "map_source" else source
    if source.startswith("atlas:"):
        atlas.decode(source[len("atlas:"):])  # the simulator reads the photo's grey levels
    _execute(cmd, scenario, seed)
    result = load_run(out, scenario)
    for override in overrides:
        key, _, value = override.partition("=")
        result.config[key.strip()] = value.strip()
    return result


def run_swarm(scenario: str, seed: int, out_root: Path, overrides: tuple[str, ...] = ()) -> dict:
    """Runs kestrel_swarm; returns swarm.json plus the scenario's config and seed."""
    out = Path(out_root) / scenario_path(scenario).stem / str(seed)
    cmd = [str(find_sim("kestrel_swarm")), str(scenario_path(scenario)), "--seed", str(seed), "--out", str(out)]
    for override in overrides:
        cmd += ["--set", override]
    _execute(cmd, scenario, seed)
    data = json.loads((out / "swarm.json").read_text(encoding="utf-8"))
    data.update(config=scenario_config(scenario), seed=seed)
    return data


def run_many(scenarios: list[str], seeds, out_root: Path, workers: int | None = None,
             overrides: tuple[str, ...] = ()) -> list[Run]:
    """Every scenario x seed, in parallel (each run is its own process)."""
    jobs = [(name, seed) for name in scenarios for seed in seeds]
    with ThreadPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        return list(pool.map(lambda job: run(job[0], job[1], out_root, overrides), jobs))
