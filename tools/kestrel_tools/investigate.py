"""Find out which condition made a flight fail, by flying it again without each one.

A failing scenario often carries several troubles at once: wind, a GPS outage, a worn battery.
Runs repeat bit for bit, so the same seed flown without one of them shows whether that one
mattered. This does it for every condition in the file, then strips the ones that did not
matter and writes the smallest scenario that still fails the same way.

One seed can fail by luck of its sensor noise, so what is left is flown on other seeds too. Only
a condition whose absence clearly lowers the failure rate there is called a cause.

    python -m kestrel_tools.investigate runs/falsified/nominal_falsified_1.cfg
    python -m kestrel_tools.investigate my_scenario.cfg --seed 7 --confirm 20

Works on any scenario kestrel_sim or kestrel_swarm flies. Exit status 0 means every failed check
was traced to a condition, 1 that one was not, 2 that there was nothing to investigate.
"""

from __future__ import annotations

import argparse
import itertools
import sys
import tempfile
from dataclasses import dataclass, field
from math import comb
from pathlib import Path

from . import runner

# Conditions listed one after another; each entry can be taken away on its own.
LISTS = {
    "gps_outages": "GPS outage", "gps_glitches": "GPS glitch", "gps_spoofs": "GPS spoofing",
    "gps_jammers": "GPS jammer", "gps_spoofers": "GPS spoofer", "gnss_canyons": "GNSS canyon",
    "sat_faults": "satellite fault", "vo_outages": "visual odometry outage", "link_losses": "link loss",
    "comm_jammers": "radio jammer", "gyro_stuck": "stuck gyro", "gyro_offsets": "drifting gyro", "baro_frozen": "frozen barometer",
    "baro_biases": "barometer bias", "mag_disturbances": "magnetometer disturbance", "mag_outages": "magnetometer outage",
    "airspeed_faults": "iced pitot", "motor_failures": "motor failure", "wind_changes": "wind change",
    "no_fly_zones": "no-fly zone", "air_defenses": "air defense", "map_featureless": "featureless ground",
    "sensor_faults": "sensor fault", "correlated_outages": "GPS and camera outage",
    "platforms": "platform", "agent_failures": "drone failure", "agent_returns": "drone recall",
}
# Clock, delay and calibration errors: the simulator refuses them without timing_model = 1.
TIMING = ("device_clock_bias", "device_clock_drift", "sample_jitter", "cpu_delay", "vo_drop_prob", "vo_dup_prob",
          "calib_change_t", "calib_vo_scale", "calib_vo_bias")
# Conditions with one value, and the harmless value; None takes the key out, back to the simulator's default.
VALUES = {
    "battery_start": "100", "ambient_temp": "20", "sea_state": "0", "comm_drop": "0", "comm_latency": "0",
    "comm_bandwidth": "0", "payload_fraction": "0", "rain_mm_h": "0", "ridge_lift": "0", "gnss_multipath": "0",
    "false_alarm_rate": "0", "wind_zone": None, "intruder": None, "map_change": None, "detect_prob": None,
    "light": None, "visibility": None, "imu_profile": None, "accel_noise": None, "gyro_noise": None,
    # Zero, not taken out: that would bring back the ones of imu_profile = mems.
    "accel_scale": "0", "gyro_scale": "0", "imu_misalign": "0", "accel_temp": "0", "gyro_temp": "0",
    "imu_warmup": "0", "vib_accel": "0", "vib_gyro": "0", "accel_range": "0",
    "accel_bias0": None, "gyro_bias0": None, "accel_bias_rw": None, "gyro_bias_rw": None, "gps_sigma_h": None,
    "gps_sigma_v": None, "gps_vel_sigma": None, "gnss_range_sigma": None, "baro_sigma": None, "mag_sigma": None, "vo_sigma": None,
    "vo_bias_sigma": None, "vo_bias_tau": None, "vo_scale_sigma": None, "vo_delay": None, "drag_sigma": None,
    "airspeed_sigma": None, "flow_sigma": None, "radar_sigma": None, "radar_angle_sigma": None, "radar_mount_error": None,
    "terrain_map_error": "0", "terrain_map_cell": "0", "terrain_map_shift": "0", "lidar_sigma": None, "lidar_mount_error": None, "coop_sigma": None,
    **dict.fromkeys(("sensor_mismatch", "timing_model", *TIMING, "gnss_reflection_prob", "gnss_reflection_bias",
                     "deck_broadcast_drop", "deck_glare_prob")),
}
# Protections that are on unless a scenario switches them off.
PROTECTIONS = ("spoof_monitor", "safety_monitor", "path_planning", "raim", "drag_aiding", "ew_routing",
               "collision_avoidance", "coop_localization", "deck_window", "deck_beacon")
# Keys that only describe a condition, and go when the last one they describe does.
DETAILS = {
    "gps_glitch_offset": ("gps_glitches",), "gps_spoof_rate": ("gps_spoofs", "gps_spoofers"),
    "gnss_canyon_keep": ("gnss_canyons",), "sat_fault_prn": ("sat_faults",), "sat_fault_bias": ("sat_faults",),
    "sat_fault_rate": ("sat_faults",), "gyro_stuck_axis": ("gyro_stuck", "gyro_offsets"),
    "gyro_offset": ("gyro_offsets",), "baro_bias": ("baro_biases",),
    "faulty_channels": ("gyro_stuck", "gyro_offsets", "baro_frozen", "baro_biases", "sensor_faults"),
    "mag_disturbance": ("mag_disturbances",), "airspeed_fault_scale": ("airspeed_faults",),
    "motor_fail_efficiency": ("motor_failures",), "gnss_reflection_bias": ("gnss_reflection_prob",),
    **dict.fromkeys((*TIMING, "correlated_outages"), ("timing_model",)),
    **dict.fromkeys(("daa_sensor", "daa_fov", "daa_range", "air_tracker", "well_clear", "daa_alerts"), ("intruder", "platforms")),
}
WIND = {"wind_speed": "4", "wind_gust": "0.8"}  # the simulator's defaults: it blows unless told not to

Condition = tuple[str, int]  # key, and which entry of a list


def entries(config: dict[str, str], key: str) -> list[str]:
    return [e.strip() for e in config.get(key, "").split(",") if e.strip() not in ("", "none")]


def truths(config: dict[str, str]) -> list[str]:
    """What the simulated sensors really do, where the filter is told otherwise. Refused without sensor_mismatch = 1."""
    return [k for k in config if k.startswith("truth_")]


def conditions(config: dict[str, str]) -> dict[Condition, str]:
    """Everything in a scenario that can be taken away, with a name for each."""
    out: dict[Condition, str] = {}
    speed, gust = (float(config.get(k, v)) for k, v in WIND.items())
    if speed or gust:
        out["wind", 0] = f"wind {speed:g} m/s, gusts {gust:g} m/s"
    for key, name in LISTS.items():
        out |= {(key, i): f"{name} {entry}" for i, entry in enumerate(entries(config, key))}
    out |= {(key, 0): f"{key} = {config[key]}" for key, calm in (VALUES | dict.fromkeys(truths(config))).items() if key in config and config[key] != calm}
    out |= {(key, 0): f"{key} switched off" for key in PROTECTIONS if key in config and float(config[key]) == 0}
    return out


def without(config: dict[str, str], gone: set[Condition] | frozenset[Condition]) -> dict[str, str]:
    """The scenario with some conditions taken away."""
    out = dict(config)
    for key in {key for key, _ in gone}:
        if key == "wind":
            out |= dict.fromkeys(WIND, "0")
            out.pop("wind_from", None)
            continue
        left = [e for i, e in enumerate(entries(config, key)) if (key, i) not in gone] if key in LISTS else []
        value = ", ".join(left) or VALUES.get(key)
        if value is None:
            del out[key]
        else:
            out[key] = value
    for detail, owners in (DETAILS | dict.fromkeys(truths(config), ("sensor_mismatch",))).items():
        if any(o in config for o in owners) and not any(o in out for o in owners):
            out.pop(detail, None)
    return out


def write(config: dict[str, str], path: Path, notes: list[str] = ()) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([*(f"# {n}" for n in notes), *(f"{k} = {v}" for k, v in config.items())]) + "\n", encoding="utf-8")
    return path


@dataclass
class Flight:
    checks: dict[str, runner.Check]
    events: list[dict] = field(default_factory=list)


def same_failure(check: runner.Check, flight: Flight | None) -> bool:
    """Whether a flight fails this check in the way it failed at first. No landing at all is not the
    same failure as a wide one, nor is coming home for the battery the same as for the link."""
    now = flight.checks.get(check.rule) if flight else None
    if now is None or now.passed or (now.actual is None) != (check.actual is None):
        return False
    if isinstance(check.actual, str):  # an outcome, or "missing <event>, <event>"
        return set(check.actual.removeprefix("missing ").split(", ")) <= set(str(now.actual).removeprefix("missing ").split(", "))
    return True


class Investigation:
    def __init__(self, scenario: str, seed: int, root: Path):
        self.config = runner.scenario_config(scenario)
        if "utm_flights" in self.config:
            raise ValueError("kestrel_utm scenarios are not supported")
        self.names = conditions(self.config)
        self.seed, self.root = seed, root
        self.flown: dict[tuple[frozenset[Condition], int], Flight | None] = {}
        self.count = 0
        everything = frozenset(self.names)
        self.fly(everything)
        self.fly_all([everything - {c} for c in self.names])
        # What the mission cannot do without, such as the one vehicle it tracks, is not a condition to test.
        self.untested = [name for c, name in self.names.items() if self.fly(everything - {c}) is None]
        self.names = {c: name for c, name in self.names.items() if name not in self.untested}
        if self.untested:
            self.flown.clear()  # flights are filed by which of the names they keep

    def fly(self, kept: frozenset[Condition], seed: int | None = None) -> Flight | None:
        """The flight with only these conditions. None if the simulator refuses that scenario."""
        seed = self.seed if seed is None else seed
        self.fly_all([kept], [seed])
        return self.flown[kept, seed]

    def named(self, kept) -> list[str]:
        return [name for c, name in self.names.items() if c in kept]

    def fly_all(self, sets: list[frozenset[Condition]], seeds: list[int] | None = None) -> None:
        """Flies every set on every seed, side by side. Raises if the simulator refuses the scenario itself."""
        new = [job for job in dict.fromkeys(itertools.product(sets, seeds or [self.seed])) if job not in self.flown]
        paths = {}
        for kept, _ in new:
            if kept not in paths:
                paths[kept] = str(write(without(self.config, self.names.keys() - kept), self.root / f"{self.count + len(paths)}.cfg"))
        for (kept, seed), f in zip(new, runner.fly([(paths[kept], seed) for kept, seed in new])):
            if f.refused and kept == self.names.keys():
                raise runner.InvalidScenario(f.error)
            crashed = runner.Check("simulator", "Simulator", False, "crashed or timed out", "finishes")
            self.flown[kept, seed] = None if f.refused else Flight({c.rule: c for c in ([crashed] if f.error else f.checks)}, f.events)
        self.count += len(new)

    def smallest(self, check: runner.Check, kept: frozenset[Condition]) -> frozenset[Condition]:
        """Take conditions away one at a time for as long as the failure stays."""
        if same_failure(check, self.fly(frozenset())):
            return frozenset()
        shrinking = True
        while shrinking:
            shrinking = False
            for c in [c for c in self.names if c in kept]:
                if same_failure(check, self.fly(kept - {c})):
                    kept, shrinking = kept - {c}, True
        return kept

    def causes(self, check: runner.Check, limit: int = 60) -> tuple[list[frozenset[Condition]], bool]:
        """The smallest sets of conditions that each bring the failure on, and whether the search was
        complete. There are several when one trouble hides behind another: then no single condition
        can be blamed by taking it away alone."""
        everything = frozenset(self.names)
        self.fly_all([everything - {c} for c in self.names])
        needed = {c for c in self.names if not same_failure(check, self.fly(everything - {c}))}
        # Any other set lacks some condition of this one, so look again without each of them in turn.
        found, tried, queue = [], set(), [everything]
        while queue and len(tried) < limit:
            left = queue.pop(0)
            if left in tried or not same_failure(check, self.fly(left)):
                continue
            tried.add(left)
            kept = next((f for f in found if f <= left), None)
            if kept is None:
                kept = self.smallest(check, left)
                found.append(kept)
            queue += [left - {c} for c in self.names if c in kept - needed]
        return found, not queue

    def failures(self, check: runner.Check, kept: frozenset[Condition], seeds: list[int]) -> int:
        self.fly_all([kept], seeds)
        return sum(same_failure(check, self.fly(kept, s)) for s in seeds)

    def compare(self, kept: frozenset[Condition], c: Condition) -> tuple[frozenset[Condition], frozenset[Condition]]:
        """The two scenarios that show what c does: with nothing else, or if the simulator refuses that, with everything."""
        everything = frozenset(self.names)
        return (kept, kept - {c}) if self.fly(kept - {c}) else (everything, everything - {c})


def lowers(before: int, after: int, n: int) -> bool:
    """Whether `after` failures in n flights is fewer than `before` in n by more than luck (Fisher's exact test, 5 %)."""
    total = before + after
    return sum(comb(n, k) * comb(n, total - k) for k in range(after + 1)) / comb(2 * n, total) < 0.05


def describe(flight: Flight | None, rule: str) -> str:
    if flight is None:
        return "the simulator refuses the scenario"
    now = flight.checks.get(rule)
    if now is None:
        return "the simulator finishes" if rule == "simulator" else "the simulator crashed or timed out"
    return str(now)


def report(inv: Investigation, check: runner.Check, seeds: list[int]) -> tuple[list[str], list[frozenset[Condition]], bool]:
    """What the flights showed about one failed check: lines of text, the smallest sets that
    still fail, and whether it was traced to a cause."""
    n = len(seeds)
    found, complete = inv.causes(check)
    if found == [frozenset()]:
        lines = [str(check), "  Not caused by any condition: it fails the same way with all of them taken away. Look at the mission",
                 "  and aircraft settings, or at the check: it may expect a reaction to something."]
        if n:
            lines.append(f"  With none of them it fails on {inv.failures(check, frozenset(), seeds)} of {n} other seeds.")
        for c, name in inv.names.items():
            now = inv.fly(frozenset(inv.names) - {c})
            if now and check.rule in now.checks and now.checks[check.rule].passed:
                lines.append(f"  Yet it passes without {name}.")
        return lines, found, False

    ways: dict[frozenset[Condition], tuple[frozenset[Condition], list[str]]] = {}  # proven causes: smallest set, evidence
    for kept in found:
        lines, proven = [f"    smallest scenario: {describe(inv.fly(kept), check.rule)}"], set()
        for c in (c for c in inv.names if c in kept):
            base, less = inv.compare(kept, c)
            line = f"    without {inv.names[c]}: {describe(inv.fly(less), check.rule)}"
            matters = True
            if n:
                before, after = (inv.failures(check, k, seeds) for k in (base, less))
                matters = lowers(before, after, n)
                line += f"; on {n} other seeds it fails {after} times instead of {before}" + ("" if matters else ", which could be luck")
            if matters:
                proven.add(c)
            lines.append(line)
        ways.setdefault(frozenset(proven), (kept, lines))
    if len(ways) > 1:
        ways.pop(frozenset(), None)
    out = [str(check)]
    if len(ways) > 1:
        out.append(f"  {len(ways)} ways to bring it on, so taking away part of one may not fix it:")
    for proven, (kept, lines) in ways.items():
        out.append(f"  Caused by: {' + '.join(inv.named(proven))}" if proven else
                   "  No clear cause: this seed may fail by luck of its sensor noise. More seeds (--confirm 50) would tell.")
        if kept - proven:
            out.append(f"  Tipped this seed over, but not shown to matter on others: {'; '.join(inv.named(kept - proven))}")
        out += lines
    sets = [kept for kept, _ in ways.values()]
    spare = inv.named(inv.names.keys() - frozenset().union(*sets))
    if spare:
        out.append(f"  Not needed for it: {'; '.join(spare)}")
    if not complete:
        out.append("  There may be more ways: so many conditions can stand in for each other that the search was cut short.")
    return out, sets, frozenset() not in ways


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("scenario", help="a scenario that fails: a name in scenarios/, or a .cfg path")
    ap.add_argument("--seed", type=int, help="the seed it fails on (default: the file's own, or 1)")
    ap.add_argument("--confirm", type=int, default=20, help="other seeds to check each cause on (at least 4 to tell anything), 0 for none")
    ap.add_argument("--out", type=Path, default=runner.ROOT / "runs" / "investigated")
    args = ap.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="kestrel_investigate_") as tmp:
        try:
            config = runner.scenario_config(args.scenario)
            seed = args.seed if args.seed is not None else int(float(config.get("seed", "1")))
            inv = Investigation(args.scenario, seed, Path(tmp))
            flight = inv.fly(frozenset(inv.names))
        except (OSError, ValueError, KeyError, runner.InvalidScenario) as e:
            print(f"cannot investigate {args.scenario}: {e}", file=sys.stderr)
            return 2
        failed = [c for c in flight.checks.values() if not c.passed]
        if not failed:
            print(f"{args.scenario} passes its {len(flight.checks)} checks on seed {seed}; give the seed it fails on with --seed")
            return 2
        seeds = [s for s in range(1, args.confirm + 2) if s != seed][:args.confirm]
        causes: dict[str, list[frozenset[Condition]]] = {}
        all_traced = True
        for check in failed:
            lines, causes[check.rule], traced = report(inv, check, seeds)
            all_traced &= traced
            print("\n".join(lines), "\n", sep="")

        stem = runner.scenario_path(args.scenario).stem
        for i, kept in enumerate(dict.fromkeys(k for sets in causes.values() for k in sets), 1):
            mine = [c for c in failed if kept in causes[c.rule]]
            # Only the checks it is about: the rest may expect a condition that is gone.
            keep = {f"expect_{c.rule}" for c in mine}
            small = {k: v for k, v in without(inv.config, inv.names.keys() - kept).items()
                     if k != "description" and (not k.startswith("expect_") or k in keep or "simulator" in causes)}
            path = write(small | {"name": f"{stem}_smallest_{i}", "seed": str(seed)}, args.out / f"{stem}_smallest_{i}.cfg",
                         [f"The least of {stem} that still fails, found by kestrel_tools.investigate.",
                          *(describe(inv.fly(kept), c.rule) for c in mine)])
            print("wrote", path)
            for e in (e for e in inv.fly(kept).events if e["kind"] != "waypoint"):
                print(f"  {e['t']:7.1f} s  {e['kind']}  {e['detail']}")
        rest = [k for k in config if not k.startswith("expect_") and k not in {"name", "description", "seed", *LISTS, *VALUES, *PROTECTIONS, *DETAILS, *WIND, "wind_from", *truths(config)}]
        if inv.untested:
            print(f"Not tested, as the simulator refuses the scenario without it: {'; '.join(inv.untested)}")
        print(f"{inv.count} flights." + (f" Left as they were, as part of the mission or aircraft: {', '.join(rest)}." if rest else ""))
    return 0 if all_traced else 1


if __name__ == "__main__":
    sys.exit(main())
