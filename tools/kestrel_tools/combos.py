"""Combine faults and find the combinations that break the autonomy.

`kestrel_study falsify` searches the ranges you name; this picks the faults itself, from the catalogue below.
Every fault is flown alone, then every pair (and with --order 3 every triple), at the same
strength and on the same seeds, so a combination can be compared with its own parts. What it
looks for is an interaction: a combination that fails although every smaller one inside it
passes. The failure search then looks for the most damaging version of the worst few, and each
distinct failure is written out as a scenario file that reproduces it.

    python -m kestrel_tools.combos gps_denied_survey --seeds 1 2 3 --max-flights 600

Coming home early on a dead link is right, not a failure, so a flight is not judged by the
scenario's own expect_* lines but by whether the aircraft survives (see `survival`).
The first seed flies every fault at mid-range; each further seed draws its own strengths.
Exit status 1 means some fault or combination failed, 2 that there was nothing to compare with.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import tempfile
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

import numpy as np

from . import runner


@dataclass(frozen=True)
class Fault:
    name: str
    vary: tuple[str, ...]  # key=template, as kestrel_study takes them; the middle of every range must still be a fault
    needs: tuple[tuple[str, str], ...] = ()  # options the scenario must already have
    part: str = ""  # two faults of the same part contradict each other

    @property
    def settings(self) -> dict[str, str]:
        return dict(v.split("=", 1) for v in self.vary)


@dataclass
class Candidate:
    unit: np.ndarray  # where in [0, 1]^dims, all the templates' placeholders in order
    overrides: tuple[str, ...]
    robustness: float  # the smallest margin of its checks: below zero, at least one failed
    seed: int
    failed: list[str]


def search(scenario: str, vary: list[str], seed: int, iterations: int, population: int, rng_seed: int = 0,
           workers: int | None = None) -> list[Candidate]:
    """Cross-entropy search for the least robust flights (kestrel_study falsify). Every candidate, worst first."""
    with tempfile.TemporaryDirectory(prefix="kestrel_search_") as tmp:
        log = Path(tmp) / "log.json"
        cmd = [str(runner.find_sim("kestrel_study")), "falsify", scenario, "--seeds", str(seed), "--iterations", str(iterations),
               "--population", str(population), "--rng-seed", str(rng_seed), "--out", tmp, "--log", str(log)]
        cmd += [a for v in vary for a in ("--vary", v)] + (["--threads", str(workers)] if workers else [])
        runner._execute(cmd, scenario, seed, timeout=60 * (3 + iterations * population), fine=(0, 1))  # 1: it found a failure
        flights = json.loads(log.read_text(encoding="utf-8"))
    broken = {True: math.inf, False: -math.inf}  # refused by the simulator, or the simulator failed
    return [Candidate(np.array(f["unit"]), tuple(f["overrides"]), broken[f["refused"]] if f["robustness"] is None else f["robustness"],
                      f["seed"], f["failed"]) for f in flights]


def distinct_failures(candidates: list[Candidate], keep: int, spacing: float = 0.1) -> list[Candidate]:
    """The worst failures, skipping any within `spacing` (in unit space) of one already kept."""
    out: list[Candidate] = []
    for c in candidates:
        if c.robustness >= 0.0 or len(out) >= keep:
            break
        if all(np.max(np.abs(c.unit - o.unit)) > spacing for o in out):
            out.append(c)
    return out


def write_scenario(base: str, c: Candidate, path: Path) -> Path:
    """The base scenario with the failing values appended (later assignments win)."""
    lines = [runner.scenario_path(base).read_text(encoding="utf-8").rstrip(), "",
             f"# Found by kestrel_tools.combos: robustness {c.robustness:.3f} on seed {c.seed}.",
             *(f"#   {line}" for f in c.failed for line in f.splitlines()), f"name = {path.stem}", f"seed = {c.seed}",
             *(o.replace("=", " = ", 1) for o in c.overrides)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# shortcut: times suit the usual five-minute survey; scale them by the flight's length if long missions matter.
CATALOGUE = (
    Fault("gps_outage", ("gps_outages={20:200}-{+60:300}",)),
    Fault("gps_glitch", ("gps_glitches={20:250}-{+10:60}", "gps_glitch_offset={20:150}")),
    Fault("slow_spoof", ("gps_spoofs={20:200}-{+100:400}", "gps_spoof_rate={0.2:1}")),
    Fault("vo_loss", ("vo_outages={20:200}-{+60:300}",)),
    Fault("link_loss", ("link_losses={30:250}-{+10:200}",)),
    Fault("stuck_gyro", ("gyro_stuck={30:250}-{+100:300}",)),
    Fault("frozen_baro", ("baro_frozen={20:250}-{+30:200}",), part="barometer"),
    Fault("biased_baro", ("baro_biases={20:250}-{+30:200}", "baro_bias={5:30}"), part="barometer"),
    Fault("mag_disturbance", ("mag_disturbances={20:250}-{+30:200}", "mag_disturbance={0.1:0.8}")),
    Fault("motor_failure", ("motor_failures=0@{30:250}",), needs=(("rotor_model", "1"), ("airframe", "multirotor"))),
    # Together these still leave charge to take off with: a pack at -15 C locks away about 40 %.
    Fault("cold_battery", ("ambient_temp={-15:5}",)),
    Fault("part_charged_battery", ("battery_start={55:75}",)),
    Fault("strong_wind", ("wind_speed={6:12}", "wind_from={0:360}", "wind_gust={0.5:2}")),
    Fault("changing_wind", ("wind_changes={3:12} {0:360}@{30:250}",)),
)
DEFAULTS = {"airframe": "multirotor", "rotor_model": "1"}
LANDS_IN_PLACE = ("gyro_stuck", "motor_failures")  # with these the right answer is to land at once, not to go home


def applicable(scenario: str) -> tuple[list[Fault], list[str]]:
    """The catalogue's faults that can be added to a scenario, and why each of the others cannot."""
    config = DEFAULTS | runner.scenario_config(scenario)
    kept, skipped = [], []
    for f in CATALOGUE:
        missing = [f"{k} = {v}" for k, v in f.needs if config.get(k) != v]
        own = [key for key in f.settings if key in config]
        if missing:
            skipped.append(f"{f.name}: needs {' and '.join(missing)}")
        elif own:
            skipped.append(f"{f.name}: the scenario sets {', '.join(own)} itself")
        else:
            kept.append(f)
    return kept, skipped


def contradictory(combo: tuple[Fault, ...]) -> bool:
    parts = [f.part for f in combo if f.part]
    return len(parts) != len(set(parts))


def survival(config: dict[str, str]) -> dict[str, str]:
    """What any flight must manage whatever has failed, as expect_* lines (src/simulation/scoring.cpp).

    It lands (no crash, timeout or diverged filter), stays inside the fence and out of no-fly
    zones, and keeps charge in the pack. Unless a fault calls for landing at once, or the plan ends
    elsewhere, it also comes down at home to within its own 3-sigma: landing elsewhere because the
    pack ran down is a failure, since it should have turned back sooner. Finishing the survey is
    not asked for.
    """
    expect = {"expect_events": "landed", "expect_fence_respected": "yes", "expect_min_battery": "1"}
    if config.get("no_fly_zones", "none") != "none":
        expect["expect_nfz_respected"] = "yes"
    if all(config.get(k, "none") == "none" for k in LANDS_IN_PLACE) and config.get("mission_end", "rtl") == "rtl":
        expect["expect_landing_within_3sigma"] = "yes"
    return expect


def survival_scenario(scenario: str, combo: tuple[Fault, ...], folder: Path) -> str:
    """The scenario with the survival standard in place of its own expectations."""
    config = runner.scenario_config(scenario) | {k: v for f in combo for k, v in f.settings.items()}
    expect = survival(config)
    source = runner.scenario_path(scenario)
    path = folder / ("home" if "expect_landing_within_3sigma" in expect else "in_place") / source.name
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        own = [line for line in source.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("expect_")]
        lines = [*own, "", "# Survival standard (kestrel_tools.combos).", *(f"{k} = {v}" for k, v in expect.items())]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


@dataclass
class Result:
    combo: tuple[Fault, ...]
    flight: Candidate
    verdict: str = ""  # "fails alone", "interaction" or "contains <smaller combination that fails>", once judged

    def __post_init__(self) -> None:
        self.verdict = self.verdict or ("survives" if self.flight.robustness >= 0 else "fails")

    @property
    def name(self) -> str:
        return " + ".join(f.name for f in self.combo) or "no fault"


@dataclass
class Bench:
    """Flies combinations of one scenario, up to a limit on the number of flights."""

    scenario: str
    folder: Path
    max_flights: int
    workers: int | None = None
    log: list[Result] = field(default_factory=list)  # every flight, in order
    short: list[str] = field(default_factory=list)  # what the limit cut

    @property
    def flown(self) -> int:
        return len(self.log)

    def fly(self, jobs: list[tuple[tuple[Fault, ...], np.ndarray, int]]) -> list[Result]:
        """One flight per (combination, point of its knobs' unit cube, seed), in order."""
        jobs = jobs[: max(0, self.max_flights - self.flown)]
        flights = runner.fly([(survival_scenario(self.scenario, combo, self.folder), seed, templates(combo), unit) for combo, unit, seed in jobs],
                             self.workers)
        results = [Result(combo, Candidate(unit, f.overrides, f.robustness, seed, f.failed)) for (combo, unit, seed), f in zip(jobs, flights)]
        self.log += results
        return results


def smaller(combo: tuple[Fault, ...]) -> list[tuple[Fault, ...]]:
    return [c for n in range(1, len(combo)) for c in combinations(combo, n)]


def combos_of(faults: list[Fault], order: int) -> list[tuple[Fault, ...]]:
    return [c for n in range(1, order + 1) for c in combinations(faults, n) if not contradictory(c)]


def dims(f: Fault) -> int:
    return sum(v.count("{") for v in f.vary)


def templates(combo: tuple[Fault, ...]) -> list[str]:
    return [v for f in combo for v in f.vary]


def screen(bench: Bench, combos: list[tuple[Fault, ...]], seeds: list[int], rng_seed: int = 0) -> list[Result]:
    """Flies every combination on every seed and judges each against its own parts on that seed."""
    rng = np.random.default_rng(rng_seed)
    singles = [c[0] for c in combos if len(c) == 1]
    strength = {(f.name, s): np.full(dims(f), 0.5) if i == 0 else rng.random(dims(f)) for i, s in enumerate(seeds) for f in singles}
    jobs = [(c, np.concatenate([strength[f.name, s] for f in c]), s) for c in combos for s in seeds]
    results = bench.fly(jobs)
    if len(results) < len(jobs):
        bench.short.append(f"{len(jobs) - len(results)} of {len(jobs)} screening flights")
    failed = {(r.combo, r.flight.seed) for r in results if r.flight.robustness < 0}
    for r in results:
        if r.flight.robustness == math.inf:
            r.verdict = "refused by the simulator"
        elif r.flight.robustness < 0:
            inside = next((c for c in smaller(r.combo) if (c, r.flight.seed) in failed), None)
            r.verdict = (f"contains {' + '.join(f.name for f in inside)}" if inside else
                         "interaction" if len(r.combo) > 1 else "fails alone")
    return results


def worsen(bench: Bench, found: Result, iterations: int, population: int, keep: int, rng_seed: int = 0) -> list[Result]:
    """The most damaging distinct versions of an interaction whose parts still pass at the same strengths."""
    allowed = min(iterations, max(0, bench.max_flights - bench.flown) // population)
    if allowed < iterations:
        bench.short.append(f"all of the search of {found.name}")
    iterations = allowed
    tried = [found]
    if iterations:
        base = survival_scenario(bench.scenario, found.combo, bench.folder)
        searched = search(base, templates(found.combo), found.flight.seed, iterations, population, rng_seed, bench.workers)
        tried += [Result(found.combo, c) for c in searched]
        bench.log += tried[1:]
    tried.sort(key=lambda r: r.flight.robustness)
    out: list[Result] = []
    for c in distinct_failures([r.flight for r in tried], 2 * keep):
        if len(out) == keep:
            break
        strength = dict(zip(found.combo, np.split(c.unit, np.cumsum([dims(f) for f in found.combo])[:-1])))
        parts = smaller(found.combo)
        alone = bench.fly([(p, np.concatenate([strength[f] for f in p]), c.seed) for p in parts])
        if len(alone) == len(parts) and all(r.flight.robustness >= 0 for r in alone):
            out.append(next(r for r in tried if r.flight is c))
            out[-1].verdict = "interaction"
    return out or [found]  # the version from the screen, whose parts have already passed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("scenario", help="single-vehicle scenario name in scenarios/, or a .cfg path")
    ap.add_argument("--order", type=int, choices=(2, 3), default=2, help="largest combination: pairs or triples")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    ap.add_argument("--worst", type=int, default=3, help="interactions to search for a more damaging version")
    ap.add_argument("--keep", type=int, default=2, help="distinct failures to write out for each of them")
    ap.add_argument("--iterations", type=int, default=4)
    ap.add_argument("--population", type=int, default=12)
    ap.add_argument("--max-flights", type=int, default=1000)
    ap.add_argument("--workers", type=int, help="flights at once (default: one per core)")
    ap.add_argument("--out", type=Path, default=runner.ROOT / "runs" / "combos")
    ap.add_argument("--rng-seed", type=int, default=0)
    args = ap.parse_args(argv)
    args.seeds = list(dict.fromkeys(args.seeds))

    faults, skipped = applicable(args.scenario)
    combos = combos_of(faults, args.order)
    stem = runner.scenario_path(args.scenario).stem
    for line in skipped:
        print("skipped", line)
    for c in combinations(faults, 2):
        if contradictory(c):
            print(f"skipped {c[0].name} + {c[1].name}: one {c[0].part} cannot have both")
    screening = len(args.seeds) * (1 + len(combos))
    search = args.worst * (args.iterations * args.population + 2 * args.keep * (2**args.order - 2))
    print(f"{stem}: {len(faults)} faults, {len(combos)} combinations of up to {args.order} on {len(args.seeds)} seeds: "
          f"{screening} flights, then at most {search} to search the worst interactions (limit {args.max_flights})", flush=True)

    with tempfile.TemporaryDirectory(prefix="kestrel_combos_") as tmp:
        bench = Bench(args.scenario, Path(tmp), args.max_flights, args.workers)
        baseline = bench.fly([((), np.empty(0), s) for s in args.seeds])
        bad = [r.flight for r in baseline if not 0 <= r.flight.robustness < math.inf]
        if bad or not baseline:
            print("The scenario does not survive without added faults, so nothing can be compared with it:",
                  "; ".join(bad[0].failed) if bad else "no flights allowed", file=sys.stderr)
            return 2
        results = screen(bench, combos, args.seeds, args.rng_seed)
        ranked = sorted((r for r in results if r.flight.robustness < 0), key=lambda r: r.flight.robustness)
        worst: dict[str, Result] = {}  # each interaction on its worst seed
        for r in ranked:
            if r.verdict == "interaction":
                worst.setdefault(r.name, r)
        interactions = list(worst.values())

        args.out.mkdir(parents=True, exist_ok=True)
        written = []
        for r in interactions[: args.worst]:
            for i, v in enumerate(worsen(bench, r, args.iterations, args.population, args.keep, args.rng_seed), 1):
                base = survival_scenario(args.scenario, v.combo, bench.folder)
                path = args.out / f"{stem}_{'-'.join(f.name for f in v.combo)}_{i}.cfg"
                written.append((write_scenario(base, v.flight, path), v))

    table = args.out / f"{stem}.csv"
    with open(table, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["faults", "seed", "verdict", "robustness", "failed", "overrides"])
        for r in bench.log:
            out.writerow([r.name, r.flight.seed, r.verdict, f"{r.flight.robustness:.4f}", "; ".join(r.flight.failed), "; ".join(r.flight.overrides)])

    def show(title: str, rows: list[Result]) -> None:
        print(f"{title}: {len(rows)}")
        for r in rows:
            print(f"  {r.flight.robustness:+.3f} seed {r.flight.seed}  {r.name}: {'; '.join(r.flight.failed)}")

    print(f"{bench.flown} flights")
    show("Interactions (fail together, pass apart)", interactions)
    show("Faults that fail alone", [r for r in ranked if r.verdict == "fails alone"])
    print(f"Combinations that only contain a smaller failure: {len({r.name for r in ranked if r.verdict.startswith('contains')})}")
    if refused := [r for r in results if r.flight.robustness == math.inf]:
        show("Refused by the simulator, so not tested", refused)
    for path, v in written:
        print(f"wrote {path} ({v.flight.robustness:+.3f}: {'; '.join(v.flight.failed)})")
    print("wrote", table)
    if bench.short:
        print(f"Cut short by --max-flights {args.max_flights}: did not fly", " or ".join(bench.short))
    return 1 if ranked else 0


if __name__ == "__main__":
    sys.exit(main())
