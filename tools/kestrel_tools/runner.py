"""Run the simulator and load what it writes: telemetry, and each flight's metrics and checks (src/simulation/scoring.cpp)."""

from __future__ import annotations

import csv
import json
import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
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
CHECK_FAILED = 3  # the exit status of --check when the flight is fine but an expect_ line is not met


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


class InvalidScenario(RuntimeError):
    """The simulator rejected the scenario before starting a run."""


def _execute(cmd: list[str], scenario: str, seed, timeout: float = 180, text: str | None = None,
             fine: tuple[int, ...] = (0, CHECK_FAILED)) -> str:
    label = f"{Path(cmd[0]).stem} failed for {scenario} seed {seed}"
    try:
        proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", check=False, timeout=timeout, env=ENVIRONMENT, input=text)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{label}: timed out after {exc.timeout} s") from exc
    if proc.returncode not in fine:
        error = InvalidScenario if proc.returncode == 2 else RuntimeError
        raise error(f"{label} (exit {proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout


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
class Check:
    """One `expect_<rule> = <limit>` line of a scenario, passed or failed."""

    rule: str
    label: str
    passed: bool
    actual: object
    limit: str
    margin: float = 0.0  # how far inside the limit, relative to it: negative means failed

    def __str__(self) -> str:
        actual = f"{self.actual:.2f}" if isinstance(self.actual, float) else str(self.actual)
        return f"{'PASS' if self.passed else 'FAIL'}  {self.label}: {actual} (limit {self.limit})"


def _checks(score: dict, config: dict[str, str]) -> list[Check]:
    """A score's checks, in the order of the scenario file."""
    order = {key: i for i, key in enumerate(config)}
    return sorted((Check(**c) for c in score["checks"]), key=lambda c: order.get("expect_" + c.rule, 0))


@dataclass
class Run:
    scenario: str
    seed: int
    summary: dict
    telemetry: dict[str, np.ndarray]
    events: list[dict]
    config: dict[str, str]
    metrics: dict = field(default_factory=dict)  # both empty when the scenario has no expect_ lines
    checks: list[Check] = field(default_factory=list)
    ensemble: dict | None = None  # of run_many: the NEES of all its seeds together, and the checks on it

    def col(self, name: str) -> np.ndarray:
        return self.telemetry[name]


def _telemetry(directory: Path) -> tuple[dict, list]:
    with open(directory / "telemetry.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    telemetry = {
        key: np.array([r[key] for r in rows]) if key in TEXT_COLUMNS else np.array([float(r[key]) for r in rows])
        for key in rows[0]
    }
    with open(directory / "events.csv", newline="", encoding="utf-8") as f:
        events = [{"t": float(r["t"]), "kind": r["kind"], "detail": r["detail"]} for r in csv.DictReader(f)]
    return telemetry, events


def load_run(directory: Path, scenario: str | None = None, overrides: tuple[str, ...] = (), *, scores_only: bool = False) -> Run:
    """Read a flight. Score-only comparisons need neither the telemetry nor the events CSV."""
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    config = scenario_config(scenario, overrides) if scenario else {}
    score = _score(directory / "score.json", f"{summary.get('config_fingerprint')}/{summary['seed']}", summary.get("scored"))
    metrics = score["metrics"]
    # Older runs have no run ID. Their summaries round the time to six significant digits.
    if metrics and (metrics.get("outcome") != summary["outcome"] or
                    not math.isclose(metrics["end_time"], summary["end_time"], rel_tol=1e-5, abs_tol=1e-7)):
        raise ValueError(f"Score does not match the flight in {directory}")
    telemetry, events = ({}, []) if scores_only else _telemetry(directory)
    return Run(scenario or summary["scenario"], int(summary["seed"]), summary, telemetry, events, config, score["metrics"], _checks(score, config))


def _score(path: Path, run_id: str, checked: bool | None) -> dict:
    if checked is False or (checked is None and not path.is_file()):
        return {"metrics": {}, "checks": []}
    score = json.loads(path.read_text(encoding="utf-8"))
    if score.get("run_id", run_id if checked is None else None) != run_id:
        raise ValueError(f"Score does not match the flight in {path.parent}")
    return score


def _scored(scenario: str, overrides: tuple[str, ...]) -> list[str]:
    """--check, unless the scenario has nothing to check."""
    return ["--check"] if any(k.startswith("expect_") for k in scenario_config(scenario, overrides)) else []


def _decode_photo(scenario: str, overrides: tuple[str, ...] = ()) -> None:
    config = scenario_config(scenario, overrides)
    source = config.get("map_source", "")
    if source.startswith("atlas:"):
        atlas.decode(source[len("atlas:"):])  # the simulator reads the photo's grey levels
        if config.get("camera_flight") == "1":
            atlas.decode_camera(source[len("atlas:"):])


def _sim_cmd(scenario: str, out: Path, overrides: tuple[str, ...], sim: Path | None = None) -> list[str]:
    cmd = [str(sim or find_sim("kestrel_sim")), str(scenario_path(scenario)), "--out", str(out), *_scored(scenario, overrides)]
    for override in overrides:
        cmd += ["--set", override]
    _decode_photo(scenario, overrides)
    return cmd


def run(scenario: str, seed: int, out_root: Path, overrides: tuple[str, ...] = (), flags: tuple[str, ...] = ()) -> Run:
    """One kestrel_sim run. Overrides (key=value) also apply to the config the metrics read. `flags` go to kestrel_sim as they are."""
    out = Path(out_root) / scenario_path(scenario).stem / str(seed)
    _execute(_sim_cmd(scenario, out, overrides) + ["--seed", str(seed), *flags], scenario, seed)
    return load_run(out, scenario, overrides)


def run_swarm(scenario: str, seed: int, out_root: Path, overrides: tuple[str, ...] = ()) -> dict:
    """Runs kestrel_swarm; returns swarm.json plus the scenario's config, the seed, the metrics and the checks."""
    out = Path(out_root) / scenario_path(scenario).stem / str(seed)
    cmd = [str(find_sim("kestrel_swarm")), str(scenario_path(scenario)), "--seed", str(seed), "--out", str(out), *_scored(scenario, overrides)]
    for override in overrides:
        cmd += ["--set", override]
    _execute(cmd, scenario, seed)
    data = json.loads((out / "swarm.json").read_text(encoding="utf-8"))
    config = scenario_config(scenario, overrides)
    # The comparison tool also runs older swarm binaries, whose scores lack run IDs.
    score = _score(out / "score.json", f"{data['scenario']}/{seed}", None if "--check" in cmd else False)
    data.update(config=config, seed=seed, metrics=score["metrics"], checks=_checks(score, config))
    return data


@dataclass
class Flight:
    """One of `fly`'s flights: scored, with no telemetry."""

    overrides: tuple[str, ...] = ()
    refused: bool = False  # the simulator did not accept the scenario
    error: str = ""        # why it was refused, or how the simulator failed
    metrics: dict = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)

    @property
    def robustness(self) -> float:
        """The smallest margin of its checks: below zero, at least one failed."""
        if self.error:
            return math.inf if self.refused else -math.inf
        return min((c.margin for c in self.checks), default=math.inf)

    @property
    def failed(self) -> list[str]:
        return [self.error] if self.error else [str(c) for c in self.checks if not c.passed]


def fly(jobs: list[tuple], workers: int | None = None) -> list[Flight]:
    """Many flights in one `kestrel_study` process, scored and in order, with no files written.

    A job is (scenario, seed) or (scenario, seed, templates, point): key=template overrides, and the
    numbers in [0, 1] that fill their {lo:hi} placeholders."""
    if not jobs:
        return []
    lines = []
    for scenario, seed, *rest in jobs:
        templates, point = rest if rest else ((), ())
        _decode_photo(scenario)
        lines.append("\t".join([str(scenario_path(scenario)), str(seed), " ".join(repr(float(u)) for u in point), *templates]))
    threads = workers or os.cpu_count() or 1
    try:
        out = _execute([str(find_sim("kestrel_study")), "fly", "--threads", str(threads)], str(jobs[0][0]), jobs[0][1],
                       timeout=180 * (1 + len(jobs) / threads), text="\n".join(lines) + "\n")
    except InvalidScenario:
        raise
    except RuntimeError as e:  # one flight took the whole process down: find out which
        return [Flight(error=f"simulator crashed or timed out: {e}")] if len(jobs) == 1 else [fly([job], workers)[0] for job in jobs]
    return [Flight(tuple(f["overrides"]), f["refused"], f["error"], f["score"]["metrics"], [Check(**c) for c in f["score"]["checks"]], f["events"])
            for f in json.loads(out)]


def run_many(scenarios: list[str], seeds, out_root: Path, workers: int | None = None,
             overrides: tuple[str, ...] = (), *, scores_only: bool = False) -> list[Run]:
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
        runs = [load_run(out / str(seed), name, overrides, scores_only=scores_only) for seed in seeds]
        if "--check" in cmd:
            together = json.loads((out / "ensemble.json").read_text(encoding="utf-8"))
            together["checks"] = [Check(**c) for c in together["checks"]]
            for run in runs:
                run.ensemble = together
        return runs

    with ThreadPoolExecutor(max_workers=max(1, cpus // threads)) as pool:
        return [r for runs in pool.map(batch, scenarios) for r in runs]
