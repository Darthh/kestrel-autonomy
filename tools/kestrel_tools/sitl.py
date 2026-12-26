"""Compare local software-in-the-loop processes over the same two-strip simulation."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import math
import time
from contextlib import ExitStack
from pathlib import Path

import numpy as np

from .contingency import kestrel_py
from .flight_env import survey_route
from .sitl_links import ARDU_RATE, LOCAL, ArduPilot, PX4, bind, mav

CONFIG = """wind_speed=0.5
wind_gust=0.1
gps_sigma_h=0.3
gps_sigma_v=0.5
rotor_wakes=1
"""
OUTAGE = (38., 41.)


def identify(kind, root):
    """Identify the actual executable, including locally rebuilt or untagged binaries."""
    binary = root / "build/px4_sitl_default/bin/px4" if kind == "px4" else root
    if not binary.is_file():
        raise FileNotFoundError(f"missing {kind} SITL executable at {binary}")
    content = binary.read_bytes()
    version = "unlabelled"
    if kind == "px4":
        # The binary also contains many sample tags for the PX4 version-parser unit tests.
        header = binary.parents[1] / "src/lib/version/build_git_version.h"
        if header.is_file():
            source = header.read_bytes()
            tag = re.search(rb'#define PX4_GIT_TAG_STR +"([^"]+)"', source)
            sha = re.search(rb'#define PX4_GIT_VERSION_STR +"([a-f0-9]{40})"', source)
            if tag and sha and sha[1] in content:
                version = f"{tag[1].decode()} ({sha[1].decode()})"
    else:
        label = re.search(rb"(ArduCopter V[\w.-]+(?: \([a-f0-9]+\))?)\x00", content)
        if label:
            version = label[1].decode()
    return {"version": version, "sha256": hashlib.sha256(content).hexdigest()}


def segment_error(point, a, b):
    direction = b - a
    length2 = direction @ direction
    u = np.clip((point-a) @ direction / length2, 0., 1.) if length2 else 0.
    return float(np.linalg.norm(point - (a + u*direction)))


class Pilot:
    """Simulated supervisor for one local process, with its own system ID and flight trace."""
    def __init__(self, stack, kind, root, folder, index, pad, seed):
        self.kind, self.pad, self.ident = kind, pad, index+1
        self.route = survey_route((0, 0))
        self.position = self.peer = None
        self.state_time = self.start = self.finish = None
        self.armed, self.stage, self.mode = False, 0, None
        self.trace = csv.writer(stack.enter_context((folder / "trace.csv").open("w", newline="")))
        self.trace.writerow(["s", "north", "east", "down", "est_n", "est_e", "est_d", "charge", "goal", "armed"])
        self.events = stack.enter_context((folder / "events.log").open("w", buffering=1))
        self.error2, self.route_error2 = [], []
        self.separation = math.inf
        self.peak = self.speed = 0.
        self.gps_on, self.gps_sent, self.gps_fixes = None, None, []
        self.recovery = self.stable = None
        if kind == "kestrel":
            return
        port = 14540 + index
        self.udp = bind(stack, port)
        self.udp.setblocking(False)
        self.codec = mav.MAVLink(None, srcSystem=255, srcComponent=190)
        self.codec.robust_parsing = True
        if kind == "px4":
            self.link = PX4(stack, root, folder, index, pad, port, seed)
        elif kind == "ardupilot":
            self.link = ArduPilot(stack, root, folder, index, pad, port)
        else:
            raise ValueError("expected kestrel, px4 or ardupilot")

    def send(self, message):
        self.udp.sendto(message.pack(self.codec), self.peer)
        self.codec.seq = (self.codec.seq+1) % 256

    def command(self, command, *args):
        self.send(self.codec.command_long_encode(self.ident, 1, command, 0, *args, *([0.]*(7-len(args)))))

    def telemetry(self, t):
        if self.link.process.poll() is not None:
            raise RuntimeError(f"{self.kind} exited at {t:.2f} s")
        while True:
            try:
                buf, peer = self.udp.recvfrom(65535)
            except BlockingIOError:
                return
            if peer[0] != LOCAL or (self.peer and self.peer != peer):
                continue
            for m in self.codec.parse_buffer(buf) or ():
                if m.get_srcSystem() != self.ident or m.get_srcComponent() != 1:
                    continue
                kind = m.get_type()
                if kind == "HEARTBEAT":
                    expected = mav.MAV_AUTOPILOT_PX4 if self.kind == "px4" else mav.MAV_AUTOPILOT_ARDUPILOTMEGA
                    if m.autopilot != expected:
                        continue
                    self.peer, self.mode = peer, m.custom_mode
                    self.armed = bool(m.base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED)
                elif kind == "LOCAL_POSITION_NED":
                    self.position = np.array([m.x, m.y, m.z])
                    self.state_time = t
                elif kind == "PARAM_VALUE" and m.param_id == "SIM_GPS1_ENABLE":
                    self.gps_on = bool(m.param_value)
                    print(f"{t:.2f} SIM_GPS1_ENABLE={int(self.gps_on)}", file=self.events)
                elif kind == "GPS_RAW_INT" and m.fix_type >= 3 and m.time_usec != self.gps_sent:
                    self.gps_fixes.append(t)
                    self.gps_sent = m.time_usec
                elif kind in ("STATUSTEXT", "COMMAND_ACK"):
                    print(f"{t:.1f} {m}", file=self.events)

    def control(self, t, goal):
        if self.peer is None:
            return
        # Serve only the peer of this simulation's loopback link.
        sec = round(10*t) % 10 == 0
        px4 = self.kind == "px4"
        if sec:
            self.send(self.codec.heartbeat_encode(mav.MAV_TYPE_GCS, mav.MAV_AUTOPILOT_INVALID, 0, 0,
                                                  mav.MAV_STATE_ACTIVE))
            if self.position is None:
                self.command(mav.MAV_CMD_SET_MESSAGE_INTERVAL, mav.MAVLINK_MSG_ID_LOCAL_POSITION_NED, 50000)
        if self.position is None or t < 25 or self.finish is not None:
            return
        if t - self.state_time > 2:
            raise TimeoutError(f"stale {self.kind} telemetry")
        if self.stage == len(self.route)-1:
            if self.armed and sec:
                self.command(mav.MAV_CMD_NAV_LAND, 0, 0, 0, math.nan, math.nan, math.nan, 0)
            return
        # PX4 consumes a continuous local setpoint stream. ArduCopter climbs in GUIDED first.
        if px4 or self.stage > 0:
            self.send(self.codec.set_position_target_local_ned_encode(
                round(t*1000), self.ident, 1, mav.MAV_FRAME_LOCAL_NED, 0b110111111000,
                *goal, 0., 0., 0., 0., 0., 0., 0., 0.))
        if not sec or t < 28:
            return
        in_mode = ((self.mode >> 16) & 255) == 6 if px4 else self.mode == 4
        if not in_mode:
            self.command(mav.MAV_CMD_DO_SET_MODE, mav.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 6 if px4 else 4)
        elif not self.armed and self.start is None:
            self.command(mav.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        elif self.armed and not px4 and self.stage == 0 and self.position[2] > -.3:
            self.command(mav.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, -goal[2])

    def update(self, t, sample, outage=False):
        truth = np.array(sample["truth"]) - [*self.pad, 0.]
        if self.kind == "kestrel":
            self.position = np.array(sample["p"]) - [*self.pad, 0.]
            self.armed = self.finish is None and not (self.stage == len(self.route)-1 and sample["ground"])
        else:
            self.telemetry(t)
        if outage and self.kind == "ardupilot" and self.peer and round(t*10) % 5 == 0:
            # The JSON simulator generates its own GPS. Toggle only its SITL parameter.
            if not self.gps_fixes:
                self.command(mav.MAV_CMD_SET_MESSAGE_INTERVAL, mav.MAVLINK_MSG_ID_GPS_RAW_INT, 200000)
            enabled = not OUTAGE[0] <= t < OUTAGE[1]
            if t >= OUTAGE[0] and self.gps_on != enabled:
                self.send(self.codec.param_set_encode(self.ident, 1, b"SIM_GPS1_ENABLE", float(enabled),
                                                      mav.MAV_PARAM_TYPE_INT8))
        if self.armed and self.start is None:
            self.start = t
            self.initial_charge = sample["charge"]
        if self.start is not None and self.finish is None and self.position is not None:
            self.error2.append(float(np.sum((self.position-truth)**2)))
            if outage and t >= OUTAGE[1] and self.recovery is None:
                if self.error2[-1] > 9 or t - self.state_time > .5:
                    self.stable = None
                elif self.stable is None:
                    self.stable = t
                elif t - self.stable >= 1.:
                    self.recovery = t - OUTAGE[1]
            self.route_error2.append(segment_error(truth, self.route[self.stage-1], self.route[self.stage])**2)
            self.peak = max(self.peak, -float(truth[2]))
            if self.stage < len(self.route)-1 and np.linalg.norm(self.route[self.stage]-self.position) < 1.25:
                self.stage += 1
                print(f"{t:.1f} reached {self.stage}", file=self.events)
            if self.stage == len(self.route)-1 and not self.armed and sample["ground"]:
                self.finish = t
                self.landing = float(np.linalg.norm(truth[:2]))
                self.charge = sample["charge"]
        p = self.position if self.position is not None else ("", "", "")
        self.trace.writerow([t, *truth, *p, sample["charge"], self.stage, int(self.armed)])
        goal = self.route[self.stage]
        if self.kind != "kestrel":
            self.control(t, goal)
            return None
        u = np.clip(.72*(goal-self.position) - .15*np.array(sample["v"]), [-5,-5,-2], [5,5,2])
        if self.stage == len(self.route)-1:
            u[2] = .65
        return u.tolist()

    def report(self, outage=False):
        ok = self.finish is not None
        feed = {"px4": "HIL_GPS and ideal velocity", "ardupilot": "JSON state and internal GPS",
                "kestrel": "World position fixes"}[self.kind]
        gap = None
        if outage:
            fixes = self.link.gps_sent if self.kind == "px4" else self.gps_fixes
            before = [t for t in fixes if OUTAGE[0]-1 <= t < OUTAGE[0]+.5]
            after = [t for t in fixes if OUTAGE[1] <= t <= OUTAGE[1]+10]
            if before and after and not any(OUTAGE[0]+.5 <= t < OUTAGE[1] for t in fixes):
                gap = min(after) - max(before)
                if self.recovery is not None:
                    self.recovery = max(self.recovery, min(after)-OUTAGE[1])
            print(f"GPS gap {gap} s, recovery {self.recovery} s", file=self.events)
        return {"pilot": self.kind, "id": self.ident, "landed": ok, "waypoints": self.stage,
                "feed": feed, "gps_gap_s": gap, "recovery_s": self.recovery,
                "duration_s": self.finish-self.start if ok else None, "peak_m": self.peak,
                "min_separation_m": self.separation if math.isfinite(self.separation) else None,
                "route_rms_m": math.sqrt(sum(self.route_error2)/len(self.route_error2)) if self.route_error2 else None,
                "position_rms_m": math.sqrt(sum(self.error2)/len(self.error2)) if self.error2 else None,
                "landing_error_m": self.landing if ok else None, "touchdown_mps": self.speed if ok else None,
                "charge_used_pct": self.initial_charge-self.charge if ok else None}


def advance(world, pilots, actions, tick, hz, targets):
    if targets is not None:
        samples = world.step(targets)
    else:
        # A slower PX4 participant holds its last output between its 250 Hz sensor frames.
        periods = [1 if p.kind == "ardupilot" else hz//250 for p in pilots]
        for i, (p, period) in enumerate(zip(pilots, periods)):
            if tick % period == 0:
                try:
                    actions[i] = p.link.motors()
                except (TimeoutError, ConnectionError) as exc:
                    raise type(exc)(f"{p.kind} participant {i+1} stopped at tick {tick}") from exc
        samples = world.step(actions, motors=True)
        for p, period, sample in zip(pilots, periods, samples):
            if (tick+1) % period == 0:
                p.link.sense((tick+1)//period, sample)
    for i, (p, sample) in enumerate(zip(pilots, samples)):
        p.speed = max(p.speed, sample["touchdown"])
        for j in range(i):
            gap = math.dist(sample["truth"], samples[j]["truth"])
            p.separation = min(p.separation, gap)
            pilots[j].separation = min(pilots[j].separation, gap)
    if world.collision:
        raise RuntimeError(world.collision)
    return samples


def fly(kinds, roots, directory, seed=3, config=CONFIG, seconds=160, outage=False):
    """All processes must supply their controls before the world can advance."""
    if not 1 <= len(kinds) <= 10 or ("kestrel" in kinds and len(set(kinds)) > 1):
        raise ValueError("use 1..10 external processes or a separate Kestrel baseline")
    hz = ARDU_RATE if "ardupilot" in kinds else 250
    if outage and kinds[0] == "kestrel":
        raise ValueError("outage regression needs a SITL process")
    if "ardupilot" in kinds:
        for line in config.splitlines():
            key = line.partition("=")[0].strip()
            if key in {"gps_outages", "gps_spoofs", "gps_glitches", "mag_disturbances", "mag_outages",
                       "baro_biases", "baro_frozen"}:
                raise ValueError(f"ArduPilot JSON does not transport {key}")
    if outage and "px4" in kinds:
        config += f"\ngps_outages={OUTAGE[0]}-{OUTAGE[1]}\n"
    pads = [(0., 14.*i) for i in range(len(kinds))]
    world = kestrel_py().World(config, seed, pads, hz)
    samples = world.sample()
    with ExitStack() as stack:
        pilots = []
        for i, kind in enumerate(kinds):
            folder = directory / f"{kind}-{i+1}"
            folder.mkdir(parents=True, exist_ok=False)
            pilots.append(Pilot(stack, kind, roots.get(kind), folder.resolve(), i, pads[i], seed+i))
        start = time.monotonic()
        actions = [[0.]*4 for _ in pilots]
        native = kinds[0] == "kestrel"
        for tick in range(seconds*hz):
            if tick % (hz//10) == 0:
                targets = [p.update(world.time, s, outage) for p, s in zip(pilots, samples)]
                if all(p.finish is not None for p in pilots):
                    break
                if time.monotonic() - start > 300:
                    raise TimeoutError("simulator exceeded 300 seconds of wall time")
            samples = advance(world, pilots, actions, tick, hz, targets if native else None)
        return [p.report(outage) for p in pilots]


def check_survey(row, outage):
    return (row["landed"] and row["waypoints"] == 5 and row["landing_error_m"] <= 3
            and (not outage or (row["gps_gap_s"] is not None and row["gps_gap_s"] >= 2
                                and row["recovery_s"] is not None and row["recovery_s"] <= 10)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--px4", type=Path, help="PX4-Autopilot checkout with px4_sitl_default built")
    parser.add_argument("--ardupilot", type=Path, help="ArduCopter SITL executable")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fleet", nargs="+", choices=("ardupilot", "px4"))
    parser.add_argument("--seed", type=int, default=3)
    parser.add_argument("--regression", action="store_true", help="run nominal and GPS outage surveys separately")
    args = parser.parse_args()
    roots = {"px4": args.px4, "ardupilot": args.ardupilot}
    if args.fleet and any(not roots[k] for k in args.fleet):
        parser.error("provide the simulator paths used in --fleet")
    groups = [args.fleet] if args.fleet else [["kestrel"]] + [[k] for k in roots if roots[k]]
    reports = []
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        parser.error("choose a new or empty output directory")
    manifest = {"groups": groups, "seed": args.seed, "config": CONFIG, "route_ned": survey_route((0, 0)).tolist()}
    manifest["executables"] = {k: identify(k, roots[k]) for k in roots if any(k in g for g in groups)}
    if args.regression:
        if args.fleet or not any(roots.values()):
            parser.error("--regression requires at least one external executable and no fleet")
        manifest["groups"] = [[k] for k in roots if roots[k]]
        manifest["gps_outage_s"] = OUTAGE
    (args.output / "experiment.json").write_text(json.dumps(manifest, indent=2)+"\n")
    for group, outage in [(g, off) for g in manifest["groups"] for off in ((False, True) if args.regression else (False,))]:
        folder = args.output / ("outage" if outage else "nominal") if args.regression else args.output
        try:
            rows = fly(group, roots, folder, args.seed, outage=outage)
            for row in rows:
                row["outage"] = outage
                row["passed"] = check_survey(row, outage) if args.regression else row["landed"]
            reports.extend(rows)
        except (OSError, RuntimeError, ValueError) as exc:
            (args.output / "failure.json").write_text(json.dumps({"group": group, "reason": str(exc)})+"\n")
            raise
        print(reports[-len(group):], flush=True)
        (args.output / "comparison.json").write_text(json.dumps(reports, indent=2, allow_nan=False)+"\n")
        with (args.output / "comparison.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(reports[0]))
            writer.writeheader()
            writer.writerows(reports)
    if not all(r["passed"] for r in reports):
        raise SystemExit("survey failed, see comparison.json, trace.csv and events.log")


if __name__ == "__main__":
    main()
