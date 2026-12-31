"""Fly a drone from Python over MAVLink: Kestrel's own simulator, or anything that speaks the same messages.

    from kestrel_tools.drone import Drone, simulate
    with simulate(city="san-diego", speed=4) as drone:
        drone.takeoff(40)
        drone.go(120, 60, 40)            # metres north, east and up of home; routed round buildings
        drone.move(3, 0, 0, seconds=5)   # m/s north, east, up
        drone.set("MIS_SPEED", 12)
        drone.fence([(-200, -200), (-200, 600), (900, 600), (900, -200)])
        drone.home()

Drone("udpin:127.0.0.1:14550") talks to a drone that is already running.
"""
from __future__ import annotations

import math
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from pymavlink import mavutil

EARTH = 6378137.0
mavlink = mavutil.mavlink
# PX4's mode numbers, which Kestrel uses too: main mode and sub-mode.
MODES = {"offboard": (6, 0), "takeoff": (4, 2), "hold": (4, 3), "mission": (4, 4), "return": (4, 5), "land": (4, 6)}


class Refused(RuntimeError):
    """The drone answered, and said no."""


class Drone:
    def __init__(self, address="udpin:127.0.0.1:14550", timeout=10.0, speed=1.0):
        self.link = mavutil.mavlink_connection(address, source_system=255, source_component=190)
        self.timeout, self.speed = timeout, speed
        self.lock = threading.Lock()
        self.latest = {}
        self.stream = None
        beat = self.wait("HEARTBEAT")
        self.system, self.component = beat.get_srcSystem(), beat.get_srcComponent()
        base = self.wait("HOME_POSITION")
        self.base = base.latitude / 1e7, base.longitude / 1e7
        self.pad = base.x, base.y, base.z  # home in the drone's local frame, whose origin may lie elsewhere

    # --- what the drone reports
    def poll(self):
        """Take in everything that has arrived."""
        while (m := self.link.recv_match(blocking=False)) is not None:
            self.latest[m.get_type()] = m

    def wait(self, kind, check=lambda m: True, timeout=None):
        end = time.monotonic() + (timeout or self.timeout)
        while (left := end - time.monotonic()) > 0:
            m = self.link.recv_match(blocking=True, timeout=min(left, 0.5))
            if m is None:
                continue
            self.latest[m.get_type()] = m
            if m.get_type() == kind and check(m):
                return m
        raise TimeoutError(f"no {kind} from the drone")

    @property
    def position(self):
        """Metres north, east and up of home, as the drone estimates it."""
        self.poll()
        p = self.latest.get("LOCAL_POSITION_NED") or self.wait("LOCAL_POSITION_NED")
        north, east, down = self.pad
        return p.x - north, p.y - east, down - p.z

    @property
    def velocity(self):
        self.poll()
        p = self.latest.get("LOCAL_POSITION_NED") or self.wait("LOCAL_POSITION_NED")
        return p.vx, p.vy, -p.vz

    @property
    def attitude(self):
        """Roll, pitch and yaw in degrees."""
        self.poll()
        a = self.latest.get("ATTITUDE") or self.wait("ATTITUDE")
        return tuple(math.degrees(v) for v in (a.roll, a.pitch, a.yaw))

    @property
    def battery(self):
        self.poll()
        return (self.latest.get("SYS_STATUS") or self.wait("SYS_STATUS")).battery_remaining

    @property
    def armed(self):
        self.poll()
        return bool((self.latest.get("HEARTBEAT") or self.wait("HEARTBEAT")).base_mode & mavlink.MAV_MODE_FLAG_SAFETY_ARMED)

    @property
    def mode(self):
        self.poll()
        n = (self.latest.get("HEARTBEAT") or self.wait("HEARTBEAT")).custom_mode
        pair = (n >> 16) & 0xFF, n >> 24
        return next((name for name, m in MODES.items() if m == pair or m == (pair[0], 0)), "ready")

    # --- commands
    def command(self, number, *params, place=None, first=lambda: None):
        """Send one command and wait for its answer. `place` is (latitude, longitude, height above home). `first` is
        called before every try, for what has to be fresh when the command arrives."""
        params = (list(params) + [0.0] * 7)[:7]
        self.poll()
        tries = 5
        for attempt in range(tries):  # a radio loses packets: ask again, marked as a repeat
            first()
            with self.lock:
                if place is None:
                    self.link.mav.command_long_send(self.system, self.component, number, attempt, *params)
                else:
                    lat, lon, up = place
                    self.link.mav.command_int_send(self.system, self.component, mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, number, 0, 0,
                                                   *params[:4], round(lat * 1e7), round(lon * 1e7), up)
            try:
                result = self.wait("COMMAND_ACK", lambda m: m.command == number, self.timeout / tries).result
                break
            except TimeoutError:
                if attempt == tries - 1:
                    raise
        if result != mavlink.MAV_RESULT_ACCEPTED:
            raise Refused(f"command {number}: {mavlink.enums['MAV_RESULT'][result].name}")

    def set_mode(self, name):
        self.command(mavlink.MAV_CMD_DO_SET_MODE, 1, *MODES[name])
        main, sub = MODES[name]
        self.wait("HEARTBEAT", lambda m: m.custom_mode == main << 16 | sub << 24)

    def arm(self):
        self.command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1)

    def takeoff(self, height=10.0):
        """Arm, climb over the pad and hold there."""
        if not self.armed:
            self.arm()
        sea = self.latest["HOME_POSITION"].altitude / 1e3
        self.command(mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, sea + height)
        self.until(lambda: abs(self.position[2] - height) < 1.5 and self.landed_state == 2, 60 + 2 * height)

    @property
    def landed_state(self):
        self.poll()
        return self.latest["EXTENDED_SYS_STATE"].landed_state if "EXTENDED_SYS_STATE" in self.latest else 0

    def until(self, done, seconds):
        """Wait for something to be true, `seconds` of flight at most."""
        end = time.monotonic() + seconds / self.speed + 2
        while not done():
            if time.monotonic() > end:
                raise TimeoutError("the drone did not get there in time")
            time.sleep(0.02)

    def go(self, north, east, up, wait=True, within=5.0, seconds=300.0):
        """Fly to metres north, east and up of home, and stay there."""
        lat = self.base[0] + math.degrees(north / EARTH)
        lon = self.base[1] + math.degrees(east / (EARTH * math.cos(math.radians(self.base[0]))))
        self.command(mavlink.MAV_CMD_DO_REPOSITION, -1, 1, place=(lat, lon, up))
        if wait:
            self.until(lambda: math.dist(self.position, (north, east, up)) < within, seconds)

    def send(self, position=None, velocity=None):
        """One live setpoint: metres and m/s north, east and up. Offboard mode needs one at least every second."""
        north, east, down = self.pad
        n, e, u = position or (0, 0, 0)
        vn, ve, vu = velocity or (0, 0, 0)
        mask = 0xE00 | 0x1C0 | (0 if position else 7) | (0 if velocity else 56)
        with self.lock:
            self.link.mav.set_position_target_local_ned_send(0, self.system, self.component, mavlink.MAV_FRAME_LOCAL_NED, mask & 0xFFF,
                                                             north + n, east + e, down - u, vn, ve, -vu, 0, 0, 0, 0, 0)

    def move(self, north, east, up, seconds):
        """Fly a velocity (m/s) for some seconds of flight, then hold."""
        end = time.monotonic() + seconds / self.speed
        self.command(mavlink.MAV_CMD_DO_SET_MODE, 1, *MODES["offboard"], first=lambda: self.send(velocity=(north, east, up)))
        while time.monotonic() < end:
            self.send(velocity=(north, east, up))
            self.poll()  # unread, the reports fill the buffer and the next answer is dropped
            time.sleep(0.1 / max(1.0, self.speed))
        self.set_mode("hold")

    def home(self, wait=True):
        self.command(mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH)
        if wait:
            self.until(lambda: not self.armed, 600)

    def land(self, wait=True):
        self.command(mavlink.MAV_CMD_NAV_LAND)
        if wait:
            self.until(lambda: not self.armed, 300)

    # --- settings and the fence
    def settings(self):
        """Every setting and its value."""
        with self.lock:
            self.link.mav.param_request_list_send(self.system, self.component)
        found = {}
        while True:
            p = self.wait("PARAM_VALUE")
            found[p.param_id] = p.param_value
            if len(found) == p.param_count:
                return found

    def get(self, name):
        with self.lock:
            self.link.mav.param_request_read_send(self.system, self.component, name.encode(), -1)
        return self.wait("PARAM_VALUE", lambda p: p.param_id == name).param_value

    def set(self, name, value):
        with self.lock:
            self.link.mav.param_set_send(self.system, self.component, name.encode(), value, mavlink.MAV_PARAM_TYPE_REAL32)
        now = self.wait("PARAM_VALUE", lambda p: p.param_id == name).param_value
        if not math.isclose(now, value, rel_tol=1e-6, abs_tol=1e-6):
            raise Refused(f"{name} stays at {now}")

    def fence(self, inside=None, outside=(), circles=()):
        """Replace the geofence: stay inside one polygon and outside others (north, east corners), and outside
        circles (north, east, radius). With nothing given, clear it."""
        items = []
        spot = lambda n, e: (round((self.base[0] + math.degrees(n / EARTH)) * 1e7),
                             round((self.base[1] + math.degrees(e / (EARTH * math.cos(math.radians(self.base[0]))))) * 1e7))
        for ring, number in [(inside, mavlink.MAV_CMD_NAV_FENCE_POLYGON_VERTEX_INCLUSION)] * bool(inside) + \
                            [(r, mavlink.MAV_CMD_NAV_FENCE_POLYGON_VERTEX_EXCLUSION) for r in outside]:
            items += [(number, len(ring), *spot(*corner)) for corner in ring]
        items += [(mavlink.MAV_CMD_NAV_FENCE_CIRCLE_EXCLUSION, r, *spot(n, e)) for n, e, r in circles]
        kind = mavlink.MAV_MISSION_TYPE_FENCE
        with self.lock:
            self.link.mav.mission_count_send(self.system, self.component, len(items), kind)
        for _ in items:
            k = self.wait("MISSION_REQUEST_INT", lambda m: m.mission_type == kind).seq
            number, value, lat, lon = items[k]
            with self.lock:
                self.link.mav.mission_item_int_send(self.system, self.component, k, mavlink.MAV_FRAME_GLOBAL_INT, number, 0, 1,
                                                    value, 0, 0, 0, lat, lon, 0, kind)
        result = self.wait("MISSION_ACK", lambda m: m.mission_type == kind).type
        if result != mavlink.MAV_MISSION_ACCEPTED:
            raise Refused(f"fence: {mavlink.enums['MAV_MISSION_RESULT'][result].name}")

    def close(self):
        self.link.close()


@contextmanager
def simulate(scenario="", city=None, area=(0, -100, 400, 300), speed=1.0, seed=1):
    """Start Kestrel's simulator with these scenario lines and connect to it. `city` puts the real San Diego or
    Mission Bay round the pad, out to `area` (south, west, north, east)."""
    from .runner import find_sim
    lines, origin = scenario + "\n", None
    if city:
        from .city import LAUNCH, City
        lines += City(city).scenario(area)
        origin = LAUNCH[city]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "flight.cfg"
        path.write_text(lines)
        args = [str(find_sim("kestrel_mavlink")), "--autopilot", "--scenario", str(path), "--gcs", f"127.0.0.1:{port}", "--speed", str(speed), "--seed", str(seed)]
        if origin:
            args += ["--origin", f"{origin[0]},{origin[1]},0"]
        with open(Path(folder) / "log.txt", "w") as log:
            process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
            drone = None
            try:
                drone = Drone(f"udpin:127.0.0.1:{port}", speed=speed)
                yield drone
            finally:
                process.kill()
                process.wait()
                if drone:
                    drone.close()
