"""Exercise the SIH flight check with a simulated clock and no ROS installation."""

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def flight(monkeypatch):
    class Command:
        VEHICLE_CMD_DO_REPOSITION = 192

    ack = SimpleNamespace(VEHICLE_CMD_RESULT_ACCEPTED=0, VEHICLE_CMD_RESULT_TEMPORARILY_REJECTED=1,
                          VEHICLE_CMD_RESULT_IN_PROGRESS=5)
    msgs = SimpleNamespace(VehicleCommand=Command, VehicleCommandAck=ack, EstimatorStatusFlags=None,
                           VehicleLocalPosition=None, VehicleOdometry=None, VehicleStatus=None)
    monkeypatch.setitem(sys.modules, "px4_msgs.msg", msgs)
    monkeypatch.setitem(sys.modules, "rclpy", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "rclpy.qos", SimpleNamespace(HistoryPolicy=None, QoSProfile=None, ReliabilityPolicy=None))
    path = Path(__file__).resolve().parents[2] / "ros2/kestrel_ros/test/px4_sitl_check.py"
    check = runpy.run_path(str(path))["Check"]
    c = check.__new__(check)
    c.armed, c.failsafe, c.nav_state = True, False, 4
    c.ekf = SimpleNamespace(timestamp=1000000, x=0, y=0, vx=0, vy=0, ref_lat=47, ref_lon=8,
                            xy_valid=True, v_xy_valid=True)
    c.samples = [((0, 0, 0),)]
    c.sent = []
    c.command = SimpleNamespace(publish=lambda m: c.sent.append((m.timestamp, m.param5, m.param6)))
    c.spin = lambda seconds: setattr(c.ekf, "timestamp", c.ekf.timestamp + int(seconds * 1e6))
    clock = SimpleNamespace(monotonic=lambda: c.ekf.timestamp / 1e6)
    monkeypatch.setitem(check.fly_to.__globals__, "time", clock)
    return c


def reply(c, result):
    c.on_ack(SimpleNamespace(command=192, target_system=1, target_component=1, result=result, timestamp=c.ekf.timestamp))


@pytest.mark.parametrize("first_ack", [None, 0, 1])
def test_retries_a_missed_target_without_moving_it(flight, first_ack):
    spin = flight.spin

    def advance(seconds):
        spin(seconds)
        if len(flight.sent) == 1:
            if first_ack is not None:
                reply(flight, first_ack)
        else:
            reply(flight, 0)
            flight.ekf.x = 40

    flight.spin = advance
    assert flight.fly_to(40, 0) == 4.5
    first, retry = flight.sent
    assert first[0] < retry[0] and first[1:] == retry[1:]


def test_waypoint_retries_cannot_extend_the_deadline(flight):
    with pytest.raises(AssertionError, match="did not reach"):
        flight.fly_to(40, 0)
    assert len(flight.sent) == 3
    assert flight.ekf.timestamp == 46000000


def test_moving_aircraft_needs_no_retry_and_must_slow_down_at_target(flight):
    spin = flight.spin

    def move(seconds):
        spin(seconds)
        flight.ekf.x = min(40, flight.ekf.x + 5 * seconds)
        flight.ekf.vx = 5 if flight.ekf.timestamp <= 9000000 else 0

    flight.spin = move
    assert flight.fly_to(40, 0) == 8.5
    assert len(flight.sent) == 1


def test_permanent_rejection_stops_the_leg(flight):
    spin = flight.spin

    def reject(seconds):
        spin(seconds)
        reply(flight, 2)

    flight.spin = reject
    with pytest.raises(AssertionError, match="rejected"):
        flight.fly_to(40, 0)
    assert len(flight.sent) == 1
