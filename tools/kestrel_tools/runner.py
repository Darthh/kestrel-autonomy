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

PACKAGE = Path(__file__).resolve().parent
INSTALLED = (PACKAGE / "bin").is_dir()  # from a wheel, with the programs and scenarios inside the package
ROOT = Path.cwd() if INSTALLED else PACKAGE.parents[1]  # installed: for results and data only, never for code
SCENARIO_DIR = (PACKAGE if INSTALLED else ROOT) / "scenarios"
TEXT_COLUMNS = {"mode", "behavior"}
# What the programs are started with. Left to inherit, they would read this process's own environment while other
# threads run, and one that changes it then (pytest does, at each test) fails the start with "Errno 14, Bad address".
ENVIRONMENT = dict(os.environ)


class InvalidScenario(RuntimeError):
    """The simulator rejected the scenario before starting a run."""


def _execute(cmd: list[str], scenario: str, seed, timeout: float = 180) -> None:
    label = f"{Path(cmd[0]).stem} failed for {scenario} seed {seed}"
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout, env=ENVIRONMENT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{label}: timed out after {exc.timeout} s") from exc
    if proc.returncode:
        error = InvalidScenario if proc.returncode == 2 else RuntimeError
        raise error(f"{label} (exit {proc.returncode}): {proc.stderr.strip()}")


def find_sim(binary: str = "kestrel_sim") -> Path:
    """Use only the selected build, with the other binaries beside kestrel_sim."""
    selected = os.environ.get("KESTREL_SIM")
    if selected and binary == "kestrel_sim":
        path = Path(selected).absolute()
        if not path.is_file():
            raise FileNotFoundError(f"KESTREL_SIM does not point to a file: {path}")
        return path
    folder = Path(selected).absolute().parent if selected else PACKAGE / "bin" if INSTALLED else ROOT / "build"
    for name in (binary, binary + ".exe"):
        path = folder / name
        if path.is_file():
            return path
    raise FileNotFoundError(
        f"{binary} not found in {folder}. Build it with `cmake -B build && cmake --build build --config Release` "
        "or point KESTREL_SIM at kestrel_sim inside the build folder."
    )


def _agents(name: str) -> int:
    return int(float(scenario_config(name).get("agents", "1")))


def scenario_names() -> list[str]:
    """Single-vehicle scenarios (run with kestrel_sim); UTM scenarios run with kestrel_utm (utm.py)."""
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.cfg")
                  if _agents(p.stem) == 1 and "utm_flights" not in scenario_config(p.stem))


def swarm_names() -> list[str]:
    """Multi-vehicle scenarios (run with kestrel_swarm)."""
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.cfg") if _agents(p.stem) > 1)


def scenario_path(name: str) -> Path:
    """A scenario by name (scenarios/<name>.cfg), or any .cfg file by path."""
    return Path(name) if name.endswith(".cfg") else SCENARIO_DIR / f"{name}.cfg"


def scenario_config(name: str, overrides: tuple[str, ...] = ()) -> dict[str, str]:
    """A scenario file's key/value pairs, parsed with the same rules as the C++ side."""
    config: dict[str, str] = {}
    for line in scenario_path(name).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            key, _, value = line.partition("=")
            config[key.strip()] = value.strip()
    for override in overrides:
        key, _, value = override.partition("=")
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


def load_run(directory: Path, scenario: str, overrides: tuple[str, ...] = ()) -> Run:
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    with open(directory / "telemetry.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    telemetry = {
        key: np.array([r[key] for r in rows]) if key in TEXT_COLUMNS else np.array([float(r[key]) for r in rows])
        for key in rows[0]
    }
    with open(directory / "events.csv", newline="", encoding="utf-8") as f:
        events = [{"t": float(r["t"]), "kind": r["kind"], "detail": r["detail"]} for r in csv.DictReader(f)]
    return Run(scenario, int(summary["seed"]), summary, telemetry, events, scenario_config(scenario, overrides))


def _sim_cmd(scenario: str, out: Path, overrides: tuple[str, ...]) -> list[str]:
    cmd = [str(find_sim("kestrel_sim")), str(scenario_path(scenario)), "--out", str(out)]
    source = scenario_config(scenario, overrides).get("map_source", "")
    for override in overrides:
        cmd += ["--set", override]
    if source.startswith("atlas:"):
        atlas.decode(source[len("atlas:"):])  # the simulator reads the photo's grey levels
    return cmd


def run(scenario: str, seed: int, out_root: Path, overrides: tuple[str, ...] = ()) -> Run:
    """One kestrel_sim run. Overrides (key=value) also apply to the config the metrics read."""
    out = Path(out_root) / scenario_path(scenario).stem / str(seed)
    _execute(_sim_cmd(scenario, out, overrides) + ["--seed", str(seed)], scenario, seed)
    return load_run(out, scenario, overrides)


def run_swarm(scenario: str, seed: int, out_root: Path, overrides: tuple[str, ...] = ()) -> dict:
    """Runs kestrel_swarm; returns swarm.json plus the scenario's config and seed."""
    out = Path(out_root) / scenario_path(scenario).stem / str(seed)
    cmd = [str(find_sim("kestrel_swarm")), str(scenario_path(scenario)), "--seed", str(seed), "--out", str(out)]
    for override in overrides:
        cmd += ["--set", override]
    _execute(cmd, scenario, seed)
    data = json.loads((out / "swarm.json").read_text(encoding="utf-8"))
    data.update(config=scenario_config(scenario, overrides), seed=seed)
    return data


def run_many(scenarios: list[str], seeds, out_root: Path, workers: int | None = None,
             overrides: tuple[str, ...] = ()) -> list[Run]:
    """Every scenario x seed. Each scenario is one `kestrel_sim --seeds` process that runs its
    seeds on a native thread pool; several scenarios run at once when there are cores to spare."""
    seeds = list(seeds)
    if not seeds:
        return []
    cpus = workers or os.cpu_count() or 1
    threads = max(1, min(len(seeds), cpus))

    def batch(name: str) -> list[Run]:
        out = Path(out_root) / scenario_path(name).stem
        cmd = _sim_cmd(name, out, overrides) + ["--seeds", ",".join(map(str, seeds)), "--threads", str(threads)]
        _execute(cmd, name, f"{seeds[0]}..{seeds[-1]}", timeout=180 * len(seeds) / threads + 60)
        return [load_run(out / str(seed), name, overrides) for seed in seeds]

    with ThreadPoolExecutor(max_workers=max(1, cpus // threads)) as pool:
        return [r for runs in pool.map(batch, scenarios) for r in runs]
