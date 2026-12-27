"""Every way every navigation sensor can fail, one flight each: which ones does the autonomy survive and notice?

    python -m kestrel_tools.faults nominal --seeds 1 2 3
    python -m kestrel_tools.faults nominal --channels 3 --output docs/results/faults.json

Each cell of the table is one sensor failing in one way (scenario key sensor_faults) from 100 s for 120 s, at
three strengths and on every seed. A flight survives by the rules of kestrel_tools.combos: it lands, inside the
fence, with charge left, and where it thinks it is. `noticed` is the share of flights that logged the sensor as
faulty, and how soon. A fault that is survived without being noticed is fine if the error stays small, so the
worst position error is given too. The exit status is 1 when a flight does not survive, unless --report.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import combos, runner

START, END = 100, 220  # s
# Strengths from barely above the sensor's own noise to a sensor that is plainly broken.
AMOUNTS = {
    "accel": {"bias": (0.3, 1, 3), "drift": (0.003, 0.01, 0.03), "noise": (0.2, 1, 3), "scale": (1.05, 1.2, 0.5), "spikes": (2, 10, 50)},
    "gyro": {"bias": (0.01, 0.05, 0.2), "drift": (0.0001, 0.0005, 0.002), "noise": (0.01, 0.05, 0.2), "scale": (1.05, 1.2, 0.5), "spikes": (0.1, 1, 5)},
    "gps": {"bias": (5, 20, 100), "drift": (0.2, 1, 5), "noise": (3, 10, 40), "spikes": (10, 50, 500)},
    "baro": {"bias": (2, 10, 40), "drift": (0.05, 0.2, 1), "noise": (1, 4, 15), "scale": (1.1, 1.5, 0.5), "spikes": (3, 20, 200)},
    "mag": {"bias": (0.1, 0.4, 1.5), "drift": (0.002, 0.01, 0.05), "noise": (0.1, 0.4, 1.5), "spikes": (0.2, 1, 3)},
    "vo": {"bias": (0.3, 1, 5), "drift": (0.003, 0.02, 0.1), "noise": (0.3, 1, 5), "scale": (1.1, 1.5, 0.3), "spikes": (0.5, 3, 20)},
}
AXIS = {"accel": ".x", "gyro": ".z"}  # an IMU loses one axis at a time
# What the log says when the autonomy has seen through a sensor.
NOTICED = {"accel": ("imu_fault", "imu_noisy", "nav_channel_switch", "camera_doubted"), "gyro": ("imu_fault", "imu_noisy", "nav_channel_switch", "camera_doubted"),
           "gps": ("gps_isolated", "gps_rejected", "gps_spoof_detected"), "baro": ("baro_isolated", "nav_channel_switch"),
           "mag": ("mag_isolated", "compass_isolated", "nav_channel_switch"), "vo": ("vo_isolated", "camera_doubted")}


@dataclass
class Cell:
    sensor: str
    kind: str
    amount: float | None
    survived: int = 0
    flights: int = 0
    failed: list[str] = field(default_factory=list)  # "seed 3: what it did"
    delays: list[float] = field(default_factory=list)  # s until noticed, of the flights that did
    worst: float = 0.0  # m, horizontal position error

    @property
    def fault(self) -> str:
        amount = "" if self.amount is None else f" {self.amount:g}"
        return f"{self.sensor}{AXIS.get(self.sensor, '')} {self.kind} {START}-{END}{amount}"


def cells(sensors=tuple(AMOUNTS)) -> list[Cell]:
    out = []
    for sensor in sensors:
        if sensor not in AXIS:
            out.append(Cell(sensor, "out", None))
        out.append(Cell(sensor, "stuck", None))
        out += [Cell(sensor, kind, a) for kind, amounts in AMOUNTS[sensor].items() for a in amounts]
    return out


def fly(scenario: str, seeds, channels: int = 1, sensors=tuple(AMOUNTS), workers: int | None = None, extra: tuple[str, ...] = ()) -> list[Cell]:
    table = cells(sensors)
    with tempfile.TemporaryDirectory(prefix="kestrel_faults_") as tmp:
        # A broken gyro calls for landing at once, wherever that is: then only its own estimate has to be right.
        path = combos.survival_scenario(scenario, (), Path(tmp))
        jobs = [(path, seed, [f"sensor_faults={c.fault}", f"nav_channels={channels}", *extra], ()) for c in table for seed in seeds]
        flights = iter(runner.fly(jobs, workers))
    for c in table:
        for seed in seeds:
            f = next(flights)
            c.flights += 1
            if f.error or f.refused:
                c.failed.append(f"seed {seed}: {f.error or 'refused'}")
                continue
            seen = [e["t"] - START for e in f.events if e["kind"] in NOTICED[c.sensor] and START <= e["t"] <= END + 5]
            c.delays += [min(seen)] if seen else []
            c.worst = max(c.worst, f.metrics["max_err"])
            # Landing at once on a failed IMU is right: it is home that it cannot reach.
            wrong = [k for k in f.checks if not k.passed and not (k.rule == "landing_within_3sigma" and f.metrics["outcome"] == "emergency_land")]
            c.survived += not wrong
            if wrong:
                c.failed.append(f"seed {seed}: {f.metrics['outcome']}, " + "; ".join(map(str, wrong)))
    return table


def markdown(table: list[Cell]) -> str:
    lines = ["| Sensor | Fault | Strength | Survived | Noticed | After | Worst error |", "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for c in table:
        after = f"{statistics.median(c.delays):.1f} s" if c.delays else "—"
        lines.append(f"| {c.sensor}{AXIS.get(c.sensor, '')} | {c.kind} | {'' if c.amount is None else format(c.amount, 'g')} | {c.survived}/{c.flights} | "
                     f"{len(c.delays)}/{c.flights} | {after} | {c.worst:.1f} m |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("scenario", help="single-vehicle scenario name in scenarios/, or a .cfg path")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--channels", type=int, default=1, help="nav_channels: sets of IMU, barometer and compass, of which one fails")
    ap.add_argument("--sensors", nargs="+", choices=tuple(AMOUNTS), default=list(AMOUNTS))
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="scenario settings on top")
    ap.add_argument("--workers", type=int, help="flights at once (default: one per core)")
    ap.add_argument("--output", type=Path, help="write the table as JSON")
    ap.add_argument("--report", action="store_true", help="exit 0 whatever happened")
    args = ap.parse_args(argv)
    table = fly(args.scenario, args.seeds, args.channels, args.sensors, args.workers, tuple(args.set))
    print(markdown(table))
    lost = [c for c in table if c.survived < c.flights]
    total = sum(c.flights for c in table)
    print(f"\n{sum(c.survived for c in table)} of {total} flights survived; {len(lost)} of {len(table)} faults lost at least one")
    for c in lost:
        print(f"  {c.fault}: {c.failed[0]}")
    if args.output:
        args.output.write_text(json.dumps({"scenario": args.scenario, "seeds": args.seeds, "channels": args.channels, "start_s": START, "end_s": END,
                                           "faults": [{"fault": c.fault, "survived": c.survived, "flights": c.flights, "noticed": len(c.delays),
                                                       "median_delay_s": statistics.median(c.delays) if c.delays else None,
                                                       "worst_error_m": round(c.worst, 2)} for c in table]}, indent=1) + "\n", encoding="utf-8")
    return 1 if lost and not args.report else 0


if __name__ == "__main__":
    sys.exit(main())
