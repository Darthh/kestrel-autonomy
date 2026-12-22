"""Kestrel as the pilot of a real autopilot: its missions, 3-D routes and safety monitor, over MAVLink.

    python -m kestrel_tools.companion --connect udpin:127.0.0.1:14540 --plan survey.cfg
    python -m kestrel_tools.companion --connect /dev/ttyUSB0 --baud 921600 --plan survey.cfg

It runs on a computer aboard (or on the ground) next to PX4 or ArduCopter, which keep flying the
aircraft: they navigate, hold it level and drive the motors. Kestrel reads their position and sends
velocities. The person with the transmitter stays in charge:

- Kestrel never arms the aircraft and never takes control. Take off, hover over the launch point and
  switch to Offboard (PX4) or Guided (ArduCopter) yourself; the mission starts then.
- Any other flight mode, from the transmitter or a ground station, stops Kestrel at once. It does not
  switch back. Selecting Offboard or Guided again carries on.
- If the position goes stale, its accuracy is unknown or this program stops, it goes quiet, and the autopilot's own failsafe for
  lost offboard control takes over. Set and test that failsafe first (PX4: COM_OF_LOSS_T, COM_OBL_RC_ACT).
- At the end, or on any return, it brings the aircraft over the launch point and orders a landing.

Anything that can reach a network link can command the aircraft and feed this program false positions. So a
network address other than this computer's own needs `--signing-key` (the same 32-byte key as the autopilot's,
in hex; unsigned messages are then ignored) or an explicit `--allow-unsigned`.

`--check` only connects, runs the checks and prints the plan. `--takeoff` arms and takes off by itself; it
is for simulators and is refused unless the aircraft says it is one or `--simulator` is given.

This has flown simulated aircraft only. Try it first in PX4's or ArduPilot's simulator with your plan, then
with propellers off, then over open ground with a second person watching.
"""
from __future__ import annotations

import argparse
import ipaddress
import math
import os
import sys
import time
from pathlib import Path

os.environ["MAVLINK20"] = "1"  # before pymavlink is imported; signing needs it
from pymavlink import mavutil  # noqa: E402

from .contingency import kestrel_py  # noqa: E402

mavlink = mavutil.mavlink
PX4, ARDUPILOT = mavlink.MAV_AUTOPILOT_PX4, mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA
RATE = 20.0        # setpoints a second
STALE = 0.5        # s without a position before going quiet
SLOW = 5.0         # s the once-a-second readings (accuracy, battery) stay good
SETTLE = 12.0      # s at most to come to a stop over the landing point before landing
WORST_SIGMA = 5.0  # m of position error at which a mission is not started
VELOCITY_ONLY = 0b0000110111000111  # ignore position, acceleration, yaw and yaw rate


class NotReady(RuntimeError):
    pass


class Companion:
    def __init__(self, link, plan, say=print, clock=time.monotonic):
        self.link, self.say, self.clock = link, say, clock
        self.pilot = kestrel_py().Pilot(plan)
        self.kind = self.system = self.component = None
        self.mode = self.armed = None
        self.position = self.velocity = None  # in the autopilot's own local frame
        self.position_t = self.beat_t = -math.inf
        self.pad = None                       # where the plan's origin is in that frame
        self.readings = {}                    # name: (value, when)
        self.gps = 0
        self.surveyed = False
        self.landing_t = None                 # when the mission chose to land
        self.flying = self.had_control = self.landing = self.done = False
        self.last = {}
        self.started = None

    # --- the aircraft
    def listen(self):
        while (m := self.link.recv_match(blocking=False)) is not None:
            self.take(m)

    def take(self, m):
        kind = m.get_type()
        if kind == "HEARTBEAT":
            if m.autopilot == mavlink.MAV_AUTOPILOT_INVALID or m.type == mavlink.MAV_TYPE_GCS:
                return  # a ground station or a gimbal on the same link
            if self.system is None:
                self.kind, self.system, self.component = m.autopilot, m.get_srcSystem(), m.get_srcComponent()
                self.ask_for_telemetry()
        if self.system is None or m.get_srcSystem() != self.system:
            return
        now = self.clock()
        if m.get_srcComponent() != self.component and kind != "DISTANCE_SENSOR":
            return  # a camera or a second computer aboard does not speak for the autopilot
        if kind == "HEARTBEAT" and m.autopilot == self.kind:
            self.mode, self.beat_t = m.custom_mode, now
            self.armed = bool(m.base_mode & mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
        elif kind == "LOCAL_POSITION_NED" and all(map(math.isfinite, (m.x, m.y, m.z, m.vx, m.vy, m.vz))):
            self.position, self.velocity, self.position_t = (m.x, m.y, m.z), (m.vx, m.vy, m.vz), now
        elif kind == "SYS_STATUS" and m.battery_remaining >= 0:
            self.readings["battery"] = min(100.0, float(m.battery_remaining)), now
        elif kind == "GPS_RAW_INT":
            self.gps = m.fix_type
        elif kind == "ESTIMATOR_STATUS":
            self.note_sigma(m.pos_horiz_accuracy, 0.1, now)
        elif kind == "EKF_STATUS_REPORT":  # ArduPilot: a ratio to its limit, so near 1 is already poor
            self.note_sigma(5.0 * m.pos_horiz_variance, 0.5, now)
        elif kind == "DISTANCE_SENSOR" and m.orientation == mavlink.MAV_SENSOR_ROTATION_PITCH_270:
            if m.min_distance < m.current_distance < m.max_distance:
                self.readings["range"] = m.current_distance / 100, now
        elif kind == "STATUSTEXT":
            self.say(f"  aircraft: {m.text}")

    def note_sigma(self, value, least, now):
        if math.isfinite(value) and value >= 0:
            self.readings["sigma"] = max(least, value), now
        else:
            self.readings.pop("sigma", None)  # the autopilot says it does not know

    def reading(self, name, age=SLOW):
        """A reading no older than `age` seconds, or None."""
        value, when = self.readings.get(name, (None, -math.inf))
        return value if self.clock() - when <= age else None

    @property
    def sigma(self):
        value = self.reading("sigma")
        # Kestrel's own simulator reports no accuracy; a real autopilot does, or does not fly this.
        return 1.0 if value is None and self.kind == mavlink.MAV_AUTOPILOT_GENERIC else value

    @property
    def battery(self):
        return self.reading("battery")

    @property
    def range(self):
        return self.reading("range", STALE)

    def ask_for_telemetry(self):
        for number, rate in ((mavlink.MAVLINK_MSG_ID_LOCAL_POSITION_NED, 30), (mavlink.MAVLINK_MSG_ID_SYS_STATUS, 1), (mavlink.MAVLINK_MSG_ID_GPS_RAW_INT, 1),
                             (mavlink.MAVLINK_MSG_ID_ESTIMATOR_STATUS, 2), (193, 2), (mavlink.MAVLINK_MSG_ID_DISTANCE_SENSOR, 10)):
            self.command(mavlink.MAV_CMD_SET_MESSAGE_INTERVAL, number, 1e6 / rate)

    def command(self, number, *params):
        params = (list(params) + [0.0] * 7)[:7]
        self.link.mav.command_long_send(self.system, self.component, number, 0, *params)

    def in_control(self):
        """Whether the pilot has the aircraft in the mode that listens to us."""
        if self.mode is None:
            return False
        return self.mode == 4 if self.kind == ARDUPILOT else (self.mode >> 16) & 0xFF == 6

    def send(self, velocity):
        self.link.mav.set_position_target_local_ned_send(0, self.system, self.component, mavlink.MAV_FRAME_LOCAL_NED, VELOCITY_ONLY,
                                                         0, 0, 0, *velocity, 0, 0, 0, 0, 0)

    # --- before the flight
    def connect(self, seconds=15.0):
        end = self.clock() + seconds
        while self.clock() < end:
            self.listen()
            if None not in (self.position, self.battery, self.mode, self.sigma):
                return self
            time.sleep(0.02)
        missing = [n for n, v in (("heartbeat", self.system), ("local position", self.position), ("battery level", self.battery), ("position accuracy", self.sigma)) if v is None]
        raise NotReady("no " + " or ".join(missing) + " from the aircraft")

    def checks(self):
        """What is wrong with starting this plan now, as sentences."""
        wrong = []
        if self.kind not in (PX4, ARDUPILOT, mavlink.MAV_AUTOPILOT_GENERIC):
            wrong.append(f"Autopilot type {self.kind} is not PX4 or ArduPilot.")
        if self.gps < 3:
            wrong.append("There is no 3D GPS fix.")
        if self.sigma is None:
            wrong.append("The aircraft does not say how good its position is.")
        elif self.sigma > WORST_SIGMA:
            wrong.append(f"The position is only good to {self.sigma:.1f} m.")
        if self.battery is None:
            wrong.append("The aircraft does not report its battery.")
        elif self.battery < 50:
            wrong.append(f"The battery is at {self.battery:.0f}%.")
        far = max((math.hypot(n, e) for n, e, _ in self.pilot.waypoints), default=0)
        if far + 20 > self.pilot.fence:
            wrong.append(f"The plan reaches {far:.0f} m from launch, past the {self.pilot.fence:.0f} m fence.")
        return wrong

    def summary(self):
        points = self.pilot.waypoints
        length = sum(math.dist(a[:2], b[:2]) for a, b in zip([(0, 0, 0), *points], [*points, (0, 0, 0)]))
        who = {PX4: "PX4", ARDUPILOT: "ArduPilot"}.get(self.kind, "a generic autopilot")
        return (f"{who}, battery {self.battery:.0f}%, position good to {self.sigma:.1f} m\n"
                f"{len(points)} waypoints over {length:.0f} m at {self.pilot.altitude:.0f} m and {self.pilot.speed:.0f} m/s, fence {self.pilot.fence:.0f} m")

    # --- in flight
    def step(self):
        """One turn of the loop. Returns False when the flight is over."""
        self.listen()
        now = self.clock()
        if self.done:
            return False
        lost = ("position" if now - self.position_t > STALE else "heartbeat" if now - self.beat_t > 3.0 else
                "position accuracy" if self.sigma is None else "battery level" if self.battery is None else None)
        if lost and not self.landing:
            if self.flying:
                self.say(f"No {lost} from the aircraft: going quiet, and the autopilot's failsafe takes over.")
                self.flying = False
            return True
        if self.had_control and self.armed is False:
            self.done = True
            self.say("Landed and disarmed: " + ("the plan is complete." if self.surveyed else "the plan was not finished."))
            return False
        if self.landing:  # the autopilot's own landing, already ordered
            return True
        if not self.in_control():
            if self.flying:
                self.say("The pilot has control. Select Offboard or Guided to carry on.")
                self.flying = False
            if self.kind != ARDUPILOT:
                self.send((0, 0, 0))  # PX4 enters Offboard only when setpoints are already arriving
            return True
        if not self.armed:
            self.send((0, 0, 0))
            return True
        if self.pad is None:
            # The plan starts from here: the point on the ground below where control was handed over.
            self.pad = (self.position[0], self.position[1], self.pad_down())
            self.started = now
        if not self.flying:
            self.say("Kestrel has control." if not self.had_control else "Kestrel has control again.")
            self.flying = self.had_control = True
        p = tuple(a - b for a, b in zip(self.position, self.pad))
        out = self.last = self.pilot.tick(now - self.started, p, self.velocity, self.sigma, self.battery, True, self.range)
        for t, what, detail in out["events"]:
            self.surveyed |= what == "survey_complete"
            if what != "behavior":
                self.say(f"  {t:6.1f} s  {what} {detail}")
        if out["mode"] == "land" or out["finished"]:
            if self.landing_t is None:
                self.landing_t = now
            # A landing ordered on the move drifts, so stop first, over the point the mission chose: the launch
            # point, or right here in an emergency. The velocity is the mission's own, past the safety monitor.
            still = math.dist(p[:2], out["target"][:2]) < 1.0 and math.hypot(*self.velocity) < 0.4
            if out["mode"] == "land" and not still and now - self.landing_t < SETTLE:
                self.send((*out["velocity"][:2], 0.0))
                return True
            self.say("Over the landing point: the autopilot lands from here.")
            self.command(mavlink.MAV_CMD_NAV_LAND, 0, 0, 0, math.nan, math.nan, math.nan, 0)
            self.landing, self.flying = True, False
            return True
        self.send(out["velocity"])
        return True

    def pad_down(self):
        """The ground's height in the autopilot's frame: its local origin, unless a rangefinder knows better."""
        above = self.range
        return self.position[2] + above if above is not None else 0.0

    def run(self, seconds=math.inf, each=lambda: None):
        end = self.clock() + seconds
        beat = -math.inf
        while self.clock() < end:
            began = self.clock()
            if began - beat >= 1.0:
                beat = began
                self.link.mav.heartbeat_send(mavlink.MAV_TYPE_ONBOARD_CONTROLLER, mavlink.MAV_AUTOPILOT_INVALID, 0, 0, mavlink.MAV_STATE_ACTIVE)
            if not self.step():
                return True
            each()
            time.sleep(max(0.0, 1 / RATE - (self.clock() - began)))
        return False


def takeoff(craft, height, seconds=90.0):
    """Arm, climb and hand over control, as a person would. For simulators."""
    end, asked = craft.clock() + seconds, -math.inf
    while craft.clock() < end:
        craft.listen()
        up = -craft.position[2]
        if craft.kind != ARDUPILOT:
            craft.send((0, 0, 0))
        if craft.armed and up > 0.8 * height and craft.in_control():
            return
        if craft.clock() - asked > 2.0:
            asked = craft.clock()
            mode = 4 if craft.kind == ARDUPILOT else 6
            if craft.kind == ARDUPILOT and craft.mode != 4:
                craft.command(mavlink.MAV_CMD_DO_SET_MODE, 1, mode)
            elif not craft.armed:
                craft.command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1)
            elif up < 0.8 * height:
                sea = 0.0
                if craft.kind != ARDUPILOT:  # their takeoff height is above sea level, ArduPilot's above home
                    g = craft.link.messages.get("GLOBAL_POSITION_INT")
                    sea = (g.alt - g.relative_alt) / 1e3 if g else 0.0
                craft.command(mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, math.nan, math.nan, math.nan, sea + height)
            else:
                craft.command(mavlink.MAV_CMD_DO_SET_MODE, 1, mode)
        time.sleep(0.05)
    raise NotReady("the takeoff did not finish")


def local(address):
    """Whether an address is a serial port, or a socket that only this computer can reach."""
    if ":" not in address:
        return True  # a device: pymavlink's network addresses all have a port
    scheme, _, rest = address.partition(":")
    if scheme not in ("udp", "udpin", "tcp", "tcpin"):
        # A bare host:port listens there. Others (udpout, broadcast, multicast) take packets from anywhere.
        if address.count(":") != 1 or scheme in ("udpout", "udpbcast", "mcast"):
            return False
        rest = address
    host = rest.rpartition(":")[0]
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.lower() == "localhost"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--connect", required=True, help="a pymavlink address: udpin:0.0.0.0:14540, tcp:host:port or a serial port")
    p.add_argument("--baud", type=int, default=921600)
    p.add_argument("--plan", type=Path, required=True, help="a scenario file with the survey or waypoints, altitude, speed and fence")
    p.add_argument("--check", action="store_true", help="run the checks and print the plan, and nothing else")
    p.add_argument("--takeoff", action="store_true", help="arm and take off by itself (simulators only)")
    p.add_argument("--simulator", action="store_true", help="this is a simulated aircraft")
    p.add_argument("--signing-key", type=Path, help="a file with the link's 32-byte key in hex; unsigned messages are then ignored")
    p.add_argument("--allow-unsigned", action="store_true", help="accept a network link that anyone on the network can use")
    a = p.parse_args()
    if not (local(a.connect) or a.signing_key or a.allow_unsigned):
        p.error("anyone who reaches this network link could command the aircraft: use --signing-key, or --allow-unsigned if you accept that")
    if a.takeoff and not a.simulator:
        p.error("--takeoff arms the motors, so it needs --simulator. On a real aircraft, take off yourself")
    link = mavutil.mavlink_connection(a.connect, baud=a.baud, source_system=255 if a.simulator else 1,
                                      source_component=mavlink.MAV_COMP_ID_ONBOARD_COMPUTER)
    if a.signing_key:
        key = bytes.fromhex(a.signing_key.read_text().strip())
        if len(key) != 32:
            p.error("--signing-key wants 32 bytes in hex")
        link.setup_signing(key, sign_outgoing=True)
    try:
        craft = Companion(link, a.plan.read_text()).connect()
        print(craft.summary())
        wrong = craft.checks()
        for line in wrong:
            print("NOT READY:", line)
        if wrong or a.check:
            return 1 if wrong else 0
        if a.takeoff:
            takeoff(craft, min(craft.pilot.altitude, 10.0))
        else:
            print("Take off, hover over the launch point and select Offboard (PX4) or Guided (ArduCopter).")
        craft.run()
    except (NotReady, ValueError) as e:
        print("NOT READY:", e)
        return 1
    except KeyboardInterrupt:
        print("Stopped: the autopilot's failsafe takes over.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
