"""Kestrel as the pilot of another autopilot: who is in charge, and when it goes quiet."""
import math
import os
import subprocess
import time
from types import SimpleNamespace

import pytest

os.environ["MAVLINK20"] = "1"
mavutil = pytest.importorskip("pymavlink.mavutil")
pytest.importorskip("kestrel_py")
from kestrel_tools import companion  # noqa: E402
from kestrel_tools.runner import find_sim  # noqa: E402

mav = mavutil.mavlink
PLAN = "survey = 30 -30 130 30\nsurvey_spacing = 30\naltitude = 25\ncruise_speed = 8\nfence_radius = 400\n"
OFFBOARD, POSCTL = 6 << 16, 3 << 16


class FakePX4:
    """A point that flies the velocities it is sent, on a clock the test turns."""

    def __init__(self):
        self.t, self.p, self.v = 0.0, [0.0, 0.0, -20.0], [0.0, 0.0, 0.0]
        self.mode, self.armed, self.sigma, self.battery = POSCTL, True, 0.4, 90
        self.silent, self.sent, self.commands, self.inbox = set(), [], [], []
        self.mav = self  # Companion sends through link.mav

    def set_position_target_local_ned_send(self, _t, _s, _c, frame, mask, _x, _y, _z, vx, vy, vz, *_):
        assert frame == mav.MAV_FRAME_LOCAL_NED and mask & 0b111 == 0b111 and mask & 0b111000 == 0  # a velocity, nothing else
        assert all(map(math.isfinite, (vx, vy, vz))) and math.hypot(vx, vy) < 12 and abs(vz) < 5
        self.sent.append((self.t, vx, vy, vz))
        if self.mode == OFFBOARD:
            self.v = [vx, vy, vz]

    def command_long_send(self, _s, _c, number, *_):
        self.commands.append(number)
        if number == mav.MAV_CMD_NAV_LAND:
            self.mode, self.v = (4 << 16 | 6 << 24), [0, 0, 1.5]

    def heartbeat_send(self, *_):
        pass

    def message(self, kind, component=1, **fields):
        return SimpleNamespace(get_type=lambda: kind, get_srcSystem=lambda: 1, get_srcComponent=lambda: component, **fields)

    def tick(self, dt=0.05):
        self.t += dt
        self.p = [min(0.0, a + b * dt) if i == 2 else a + b * dt for i, (a, b) in enumerate(zip(self.p, self.v))]
        if self.p[2] >= 0 and self.mode >> 24 == 6:
            self.armed = False
        x, y, z = self.p
        everything = [
            self.message("HEARTBEAT", autopilot=mav.MAV_AUTOPILOT_PX4, type=2, custom_mode=self.mode, base_mode=128 if self.armed else 0),
            self.message("LOCAL_POSITION_NED", x=x, y=y, z=z, vx=self.v[0], vy=self.v[1], vz=self.v[2]),
            self.message("SYS_STATUS", battery_remaining=self.battery), self.message("GPS_RAW_INT", fix_type=3),
            self.message("ESTIMATOR_STATUS", pos_horiz_accuracy=self.sigma)]
        self.inbox += [m for m in everything if m.get_type() not in self.silent]

    def recv_match(self, blocking=False):
        return self.inbox.pop(0) if self.inbox else None


@pytest.fixture
def craft():
    px4, said = FakePX4(), []
    c = companion.Companion(px4, PLAN, say=said.append, clock=lambda: px4.t)
    c.px4, c.said = px4, said

    def fly(seconds):
        end = px4.t + seconds
        while px4.t < end - 1e-9:
            px4.tick()
            if not c.step():
                return False
        return True
    c.fly = fly
    fly(0.5)
    return c


def test_it_waits_for_the_pilot_flies_the_plan_and_lands(craft):
    assert craft.checks() == [] and "6 waypoints" in craft.summary()
    craft.fly(5)
    assert all(v[1:] == (0, 0, 0) for v in craft.px4.sent)  # nothing but standing still before the pilot hands over
    craft.px4.mode = OFFBOARD
    assert craft.fly(240) is False
    assert craft.done and not craft.px4.armed and "the plan is complete" in craft.said[-1]
    assert math.hypot(*craft.px4.p[:2]) < 1.5  # it stopped over the pad before ordering the landing
    # It asked for telemetry and a landing. It never armed, took off or changed mode.
    assert set(craft.px4.commands) == {mav.MAV_CMD_SET_MESSAGE_INTERVAL, mav.MAV_CMD_NAV_LAND}


def test_the_pilot_takes_over_at_any_time(craft):
    craft.px4.mode = OFFBOARD
    craft.fly(15)
    assert any(math.hypot(*v[1:3]) > 4 for v in craft.px4.sent)
    craft.px4.mode, craft.px4.v = POSCTL, [0, 0, 0]
    craft.px4.sent.clear()
    craft.px4.commands.clear()
    craft.fly(20)
    assert all(v[1:] == (0, 0, 0) for v in craft.px4.sent) and craft.px4.commands == []
    assert any("The pilot has control" in s for s in craft.said)
    craft.px4.mode = OFFBOARD
    assert craft.fly(240) is False and "complete" in craft.said[-1]  # and carries on when handed back


@pytest.mark.parametrize("silent, what", [("LOCAL_POSITION_NED", "position"), ("SYS_STATUS", "battery level"),
                                          ("ESTIMATOR_STATUS", "position accuracy"), ("HEARTBEAT", "heartbeat")])
def test_it_goes_quiet_when_the_aircraft_stops_reporting(craft, silent, what):
    craft.px4.mode = OFFBOARD
    craft.fly(12)
    craft.px4.silent.add(silent)
    craft.fly(6)
    craft.px4.sent.clear()
    craft.fly(5)
    assert craft.px4.sent == [] and any(s.startswith(f"No {what} ") for s in craft.said)


def test_it_does_not_trust_an_unknown_accuracy_or_another_computer_aboard(craft):
    craft.px4.sigma = math.nan
    craft.fly(0.5)
    assert any("how good its position" in s for s in craft.checks())
    craft.px4.mode = OFFBOARD
    craft.px4.sent.clear()
    craft.fly(3)
    assert craft.px4.sent == []
    craft.px4.sigma = 12.0
    craft.fly(0.5)
    assert any("only good to 12.0 m" in s for s in craft.checks())
    before = craft.position
    craft.take(craft.px4.message("LOCAL_POSITION_NED", component=154, x=500, y=0, z=-20, vx=0, vy=0, vz=0))
    assert craft.position == before


def test_a_low_battery_brings_it_home(craft):
    craft.px4.mode = OFFBOARD
    craft.fly(20)
    craft.px4.battery = 9
    assert craft.fly(120) is False
    assert "not finished" in craft.said[-1] and math.hypot(*craft.px4.p[:2]) < 5


@pytest.mark.parametrize("address, safe", [
    ("/dev/ttyUSB0", True), ("COM7", True), ("udpin:127.0.0.1:14540", True), ("tcp:localhost:5760", True), ("127.8.1.2:14550", True),
    ("udpin:0.0.0.0:14540", False), ("udpout:10.127.0.1:14550", False), ("tcp:localhost.example.com:5760", False), ("192.168.1.127:14550", False),
    ("mcast:", False), ("udpout:127.0.0.1:14550", False), ("udpbcast:127.0.0.1:14550", False), ("wsserver:127.0.0.1:80", False), ("udp:127.0.0.1.example.com:14550", False)])
def test_only_this_computer_counts_as_a_private_link(address, safe):
    assert companion.local(address) is safe


def flies_past(px4, north, east, radius):
    return min(math.hypot(p[0] - north, p[1] - east) for p in px4.track) < radius


def test_an_emergency_lands_where_it_is_and_never_crosses_a_closed_area_to_get_home():
    px4, said = FakePX4(), []
    px4.p = [0.0, 0.0, -25.0]
    # A closed area stands between the end of the first lane and home.
    craft = companion.Companion(px4, PLAN + "no_fly_zones = 60 -20 14\n", say=said.append, clock=lambda: px4.t)
    px4.track = []

    def fly(seconds, until=lambda: False):
        end = px4.t + seconds
        while px4.t < end and not until():
            px4.tick()
            px4.track.append(tuple(px4.p))
            if not craft.step():
                return False
        return True
    fly(0.5)
    px4.mode = OFFBOARD
    fly(60, until=lambda: px4.p[0] > 110)
    at = tuple(px4.p)
    assert at[0] > 110
    px4.track.clear()
    px4.battery = 3  # below battery_critical: land now, here
    assert fly(90) is False
    assert math.dist(px4.p[:2], at[:2]) < 12 and not flies_past(px4, 60, -20, 14)
    assert any("battery_critical" in s for s in said)


def test_a_plan_that_ends_in_a_landing_lands_there(craft):
    px4, said = FakePX4(), []
    there = companion.Companion(px4, "waypoints = 60 0 25, 60 40 25\nmission_end = land\naltitude = 25\nfence_radius = 400\n", say=said.append, clock=lambda: px4.t)
    px4.mode = OFFBOARD
    for _ in range(3000):
        px4.tick()
        if not there.step():
            break
    assert there.done and math.dist(px4.p[:2], (60, 40)) < 6  # a waypoint counts as reached within 4 m


def test_plans_a_real_aircraft_should_not_fly_are_refused():
    for bad in ("safety_monitor = 0\n", "airframe = vtol\n", "agents = 3\n"):
        with pytest.raises(ValueError):
            companion.Companion(FakePX4(), PLAN + bad)
    far = companion.Companion(FakePX4(), PLAN.replace("fence_radius = 400", "fence_radius = 100"))
    far.link.tick()
    far.listen()
    assert any("past the 100 m fence" in s for s in far.checks())


def test_it_flies_a_separate_simulated_aircraft_over_mavlink(tmp_path):
    """The whole path over UDP, round a closed area, with Kestrel's simulator as the other autopilot."""
    from test_mavlink import free_port
    import socket
    port, speed = free_port(socket.SOCK_DGRAM), 6.0
    sim = subprocess.Popen([str(find_sim("kestrel_mavlink")), "--autopilot", "--gcs", f"127.0.0.1:{port}", "--speed", str(speed)], stdout=subprocess.DEVNULL)
    try:
        start = time.monotonic()
        link = mavutil.mavlink_connection(f"udpin:127.0.0.1:{port}", source_system=255, source_component=191)
        said, track = [], []
        craft = companion.Companion(link, PLAN + "no_fly_zones = 80 0 12\n", say=said.append, clock=lambda: (time.monotonic() - start) * speed)
        craft.connect(20 * speed)
        assert craft.checks() == []
        companion.takeoff(craft, 20)
        assert craft.run(400, each=lambda: track.append(craft.position)), said
        assert "complete" in said[-1] and math.hypot(*craft.position[:2]) < 6
        assert max(p[0] for p in track) > 120
        assert min(math.hypot(p[0] - 80, p[1]) for p in track if p[2] < -15) > 12
    finally:
        sim.kill()
        sim.wait()
