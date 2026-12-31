"""MAVLink HIL endpoint: the codec against pymavlink, and a lockstep flight with a fake autopilot."""

import hashlib
import math
import re
import os
import socket
import subprocess
import time

import pytest

os.environ["MAVLINK20"] = "1"  # before pymavlink is imported
mavutil = pytest.importorskip("pymavlink.mavutil")
from pymavlink.dialects.v20 import ardupilotmega, common as mavlink  # noqa: E402

from kestrel_tools.drone import Refused, simulate  # noqa: E402
from kestrel_tools.runner import find_sim  # noqa: E402

EARTH_RADIUS = 6378137.0
HOVER = 0.5  # thrust-to-weight 2: half of every rotor's thrust holds the weight


def free_port(kind=socket.SOCK_STREAM) -> int:
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_frames_match_pymavlink_byte_for_byte():
    out = subprocess.run([str(find_sim("kestrel_mavlink")), "--examples"], check=True, capture_output=True, text=True, timeout=30).stdout
    ours = dict(line.split() for line in out.splitlines())
    mav = mavlink.MAVLink(None, srcSystem=42, srcComponent=1)
    expected = {
        "HEARTBEAT": mav.heartbeat_encode(2, 0, 129, 65536, 4, 3),
        "ATTITUDE": mav.attitude_encode(123456, 0.125, -0.25, 3.0, 0.5, -1.5, 0.0),
        "GLOBAL_POSITION_INT": mav.global_position_int_encode(123456, 473977420, 85455940, 498250, 10250, 120, -35, -50, 9000),
        "LANDING_TARGET": mav.landing_target_encode(2500000, 0, 12, math.atan2(0.0, 0.8), math.atan2(0.6, 0.8), 12.5, 0, 0,
                                                    0.0, 7.5, 10.0, [1, 0, 0, 0], 2, 1),
        "HIL_ACTUATOR_CONTROLS": mav.hil_actuator_controls_encode(1234567890, [0.5, 0.625, 0.75, 0.875] + [0.0] * 12, 129, 1),
        "HIL_SENSOR": mav.hil_sensor_encode(4000, 0.25, -0.5, -9.75, 0.0625, -0.03125, 0.0, 0.21875, 0.015625, 0.4375,
                                            955.25, 0.0, 488.5, 11.75, 0x1BFF, 0),
        "HIL_GPS": mav.hil_gps_encode(200000, 3, 473977420, 85455940, 488000, 30, 50, 125, 100, -75, -20, 32313, 10, 0, 0),
        "HIL_STATE_QUATERNION": mav.hil_state_quaternion_encode(40000, [0.5, 0.5, -0.5, 0.5], 0.25, -0.125, 1.0, 473977420, 85455940,
                                                                498000, 150, -20, 5, 0, 0, 12, -40, -1000),
        "SYS_STATUS": mav.sys_status_encode(0x2F, 0x2F, 0x27, 250, 65535, -1, 87, 0, 0, 0, 0, 0, 0),
        "MISSION_REQUEST_LIST": mav.mission_request_list_encode(255, 190, 1),
        "MISSION_COUNT": mav.mission_count_encode(255, 190, 513, 0),
        "MISSION_CLEAR_ALL": mav.mission_clear_all_encode(255, 190, 0),
        "MISSION_ACK": mav.mission_ack_encode(255, 190, 3, 2),
        "MISSION_REQUEST_INT": mav.mission_request_int_encode(255, 190, 258, 0),
        "MISSION_ITEM_INT": mav.mission_item_int_encode(255, 190, 3, 6, 16, 1, 1, 0.5, 2.0, 0.0, -1.25, 473977420, 85455940, 30.5, 0),
        "COMMAND_LONG": mav.command_long_encode(42, 1, 400, 2, 1.0, 0, 0, 0, 0, 0, 518.5),
        "COMMAND_ACK": mav.command_ack_encode(300, 2, 0, 0, 255, 190),
        "COMMAND_INT": mav.command_int_encode(42, 1, 6, 192, 0, 0, -1.0, 0, 0, 0, 473977420, 85455940, 25.5),
        "SET_POSITION_TARGET_LOCAL_NED": mav.set_position_target_local_ned_encode(4000, 42, 1, 1, 0xDC0, 10.5, -4.0, -20.0, 1.5, 0.25, -0.5, 0, 0, 0, 1.0, 0),
        "SET_POSITION_TARGET_GLOBAL_INT": mav.set_position_target_global_int_encode(4000, 42, 1, 6, 0xDC0, 473977420, 85455940, 20.0, 1.5, 0, 0, 0, 0, 0, 0, 0),
        "PARAM_REQUEST_READ": mav.param_request_read_encode(42, 1, b"GF_RADIUS", -1),
        "PARAM_REQUEST_LIST": mav.param_request_list_encode(42, 1),
        "PARAM_VALUE": mav.param_value_encode(b"GF_RADIUS", 350.5, 9, 8, 2),
        "PARAM_SET": mav.param_set_encode(42, 1, b"GF_RADIUS", 350.5, 9),
        "LOCAL_POSITION_NED": mav.local_position_ned_encode(4000, 10.5, -4.0, -20.0, 1.5, 0.25, -0.5),
        "GPS_RAW_INT": mav.gps_raw_int_encode(200000, 3, 473977420, 85455940, 488000, 65535, 65535, 65535, 65535, 10),
        "HOME_POSITION": mav.home_position_encode(473977420, 85455940, 488000, 1.0, 2.0, 0, [1, 0, 0, 0], 0, 0, 0),
        "EXTENDED_SYS_STATE": mav.extended_sys_state_encode(0, 2),
        "ESTIMATOR_STATUS": mav.estimator_status_encode(200000, 831, 0.25, 0, 0, 0.5, 0, 0, 1.5, 2.25),
        "EKF_STATUS_REPORT": ardupilotmega.MAVLink_ekf_status_report_message(831, 0.125, 0.0625, 0, 0.25, 0),
        "DISTANCE_SENSOR": mav.distance_sensor_encode(4000, 20, 4000, 1234, 0, 1, 25, 0),
        "STATUSTEXT": mav.statustext_encode(6, b"Ready"),
        "AUTOPILOT_VERSION": mav.autopilot_version_encode(156044, 1 << 24, 0, 0, 0, [0] * 8, [0] * 8, [0] * 8, 0, 0, 0),
    }
    assert set(ours) == set(expected)
    for name, msg in expected.items():
        mav.seq = 7
        assert ours[name] == msg.pack(mav).hex(), name


class FakeAutopilot:
    """Plays PX4's side of the simulator protocol: connects, answers every HIL_SENSOR with motor outputs."""

    def __init__(self, port):
        for _ in range(100):
            try:
                self.link = mavutil.mavlink_connection(f"tcp:127.0.0.1:{port}", source_system=1, source_component=1)
                break
            except OSError:
                time.sleep(0.1)
        # Junk the endpoint must skip: a start byte with a bad header, then bytes with no start byte (a
        # random one could declare a length longer than the rest, and the parser would wait for it).
        self.link.write(bytes([0xFD, 0x00, 0x13, 0x37]) + bytes(range(40)))
        self.link.mav.heartbeat_send(2, 12, 0, 0, 3)
        self.sensors, self.truth, self.gps = [], None, 0

    def step(self, motors):
        """Waits for the next HIL_SENSOR and answers it; returns it."""
        while True:
            m = self.link.recv_match(blocking=True, timeout=10)
            assert m is not None, "the endpoint stopped sending"
            kind = m.get_type()
            if kind == "HIL_STATE_QUATERNION":
                self.truth = m
            elif kind == "HIL_GPS":
                self.gps += 1
            elif kind == "HIL_SENSOR":
                self.sensors.append(m)
                self.link.mav.hil_actuator_controls_send(m.time_usec, list(motors) + [0.0] * 12, 128 | 1, 1)
                return m

    def height(self, ground):
        return (self.truth.alt - ground) / 1e3, -self.truth.vz / 100.0


def test_fake_autopilot_flies_kestrel_in_lockstep(tmp_path):
    port, gcs_port = free_port(), free_port(socket.SOCK_DGRAM)
    gcs = mavutil.mavlink_connection(f"udpin:127.0.0.1:{gcs_port}")
    sim = subprocess.Popen([str(find_sim("kestrel_mavlink")), "--port", str(port), "--speed", "0", "--seconds", "30",
                            "--gcs", f"127.0.0.1:{gcs_port}", "--log", str(tmp_path / "truth.csv")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        ap = FakeAutopilot(port)
        rest = [ap.step([0.0] * 4) for _ in range(250)]  # 1 s on the ground, disarmed
        ground = ap.truth.alt

        # At rest, in PX4's units and frames: FRD specific force, hPa, gauss.
        assert abs(sum(s.zacc for s in rest) / len(rest) + 9.80665) < 0.2  # plus the turn-on bias
        assert abs(sum(s.xacc for s in rest) / len(rest)) < 0.2
        assert 950 < rest[-1].abs_pressure < 960 and abs(rest[-1].pressure_alt - 488) < 3  # ISA at 488 m
        assert abs(rest[-1].zmag - 0.43) < 0.05 and abs(rest[-1].xmag - 0.21) < 0.05
        assert rest[-1].fields_updated == 0x1BFF
        assert [b.time_usec - a.time_usec for a, b in zip(rest, rest[1:])] == [4000] * (len(rest) - 1)  # lockstep, 250 Hz

        # Climb to 5 m and hold, with a small attitude and rate loop mixed onto PX4's quad X: a
        # wrong motor order would turn its damping into a push and tip the vehicle over.
        target = 5.0

        def fly(steps, boost=(0.0, 0.0, 0.0, 0.0)):
            for _ in range(steps):
                h, vz = ap.height(ground)
                w, x, y, z = ap.truth.attitude_quaternion
                roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
                pitch = math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x))))
                g = ap.sensors[-1]
                r = -0.045 * roll - 0.03 * g.xgyro
                p = -0.045 * pitch - 0.03 * g.ygyro
                yaw = -0.5 * g.zgyro
                u = HOVER + 0.08 * (target - h) - 0.12 * vz
                mix = [u - r + p + yaw, u + r - p + yaw, u + r + p - yaw, u - r - p - yaw]  # PX4 outputs 0..3
                ap.step([min(1.0, max(0.0, m + b)) for m, b in zip(mix, boost)])

        fly(250 * 12)
        h, vz = ap.height(ground)
        assert abs(h - target) < 0.3 and abs(vz) < 0.2

        # PX4's motor order, by the body rate each pair of motors turns: left side up rolls right,
        # front up pitches nose up, the counter-clockwise pair yaws right.
        def kick(boost):
            fly(25, boost)
            rates = ap.sensors[-1]
            fly(500)  # the loop levels it out again
            return rates

        r = kick([-0.05, 0.05, 0.05, -0.05])  # outputs 1, 2 are rear left and front left
        assert r.xgyro > 0.1 and abs(r.ygyro) < 0.3 * r.xgyro
        r = kick([0.05, -0.05, 0.05, -0.05])  # outputs 0, 2 are the front pair
        assert r.ygyro > 0.1 and abs(r.xgyro) < 0.3 * r.ygyro
        r = kick([0.1, 0.1, -0.1, -0.1])  # outputs 0, 1 spin counter-clockwise
        assert r.zgyro > 0.05 and abs(r.xgyro) < 0.3 * r.zgyro
        h, _ = ap.height(ground)
        assert abs(h - target) < 0.5
        assert ap.gps > 20

        # The ground station stream shows the vehicle.
        seen = {}
        while (m := gcs.recv_match(blocking=True, timeout=1)) is not None:  # keep the latest of each
            if m.get_srcSystem() == 42:
                seen[m.get_type()] = m
        assert {"HEARTBEAT", "ATTITUDE", "GLOBAL_POSITION_INT"} <= set(seen)
        assert seen["HEARTBEAT"].type == mavlink.MAV_TYPE_QUADROTOR
        assert 2.0 < seen["GLOBAL_POSITION_INT"].relative_alt / 1e3 < 8.0
        assert math.isfinite(seen["ATTITUDE"].roll)
        ap.link.close()
        out, _ = sim.communicate(timeout=30)
    finally:
        sim.kill()
    assert re.search(r"done, [1-9]\d* bad frames", out), out  # the junk was seen and dropped
    rows = (tmp_path / "truth.csv").read_text().splitlines()
    assert rows[0].startswith("t,north,east,down") and len(rows) > 100


def test_a_hard_landing_fits_px4s_imu_and_a_stopped_simulator_keeps_its_log(tmp_path):
    port, log = free_port(), tmp_path / "truth.csv"
    sim = subprocess.Popen([str(find_sim("kestrel_mavlink")), "--port", str(port), "--speed", "0", "--log", str(log)], stdout=subprocess.DEVNULL)
    try:
        ap = FakeAutopilot(port)
        # Rest, climb, tip to the right, then fall and hit the ground leaning.
        for motors in [[0.0] * 4] * 250 + [[0.6] * 4] * 250 + [[0.55, 0.65, 0.65, 0.55]] * 5 + [[0.0] * 4] * 750:
            ap.step(motors)
    finally:
        sim.terminate()  # while it waits for the next answer, as the PX4 checks stop it
        sim.wait(timeout=10)
    # PX4 holds these in 16 bits, so past 16 g or 2000 deg/s they would turn into a push or a turn the other way.
    assert max(abs(a) for s in ap.sensors for a in (s.xacc, s.yacc, s.zacc)) < 16 * 9.80665
    assert max(abs(w) for s in ap.sensors for w in (s.xgyro, s.ygyro, s.zgyro)) < math.radians(2000)
    # Level and at rest before and after, so what the IMU felt adds up to no turn and no change of speed.
    def total(name):
        rest = sum(getattr(s, name) for s in ap.sensors[:250]) / 250
        return sum(getattr(s, name) - rest for s in ap.sensors) * 0.004
    assert min(s.zacc for s in ap.sensors) < -100 and min(s.xgyro for s in ap.sensors) < -20  # it was a hard one
    assert abs(total("zacc")) < 0.5 and abs(total("xgyro")) < math.radians(1)
    text = log.read_text()
    last = text.splitlines()[-1].split(",")
    assert text.endswith("\n") and len(last) == 15
    assert float(last[0]) > ap.sensors[-1].time_usec / 1e6 - 0.11


def test_ground_station_uploads_a_mission_and_kestrel_flies_it():
    """Plays QGroundControl against --autopilot: upload a plan, arm, start it, watch it flown."""
    gcs_port = free_port(socket.SOCK_DGRAM)
    gcs = mavutil.mavlink_connection(f"udpin:127.0.0.1:{gcs_port}", source_system=255, source_component=190)
    sim = subprocess.Popen([str(find_sim("kestrel_mavlink")), "--autopilot", "--gcs", f"127.0.0.1:{gcs_port}", "--speed", "20",
                            "--seconds", "600"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lat0, lon0 = 47.397742, 8.545594  # the default --origin

    def expect(kind):
        m = gcs.recv_match(type=kind, blocking=True, timeout=10)
        assert m is not None, f"no {kind}"
        return m

    def local(m):
        north = (m.lat / 1e7 - lat0) * math.pi / 180 * EARTH_RADIUS
        east = (m.lon / 1e7 - lon0) * math.pi / 180 * EARTH_RADIUS * math.cos(math.radians(lat0))
        return north, east

    def command(cmd, *params):
        gcs.mav.command_long_send(42, 1, cmd, 0, *(list(params) + [0.0] * 7)[:7])
        ack = expect("COMMAND_ACK")
        assert ack.command == cmd
        return ack.result

    try:
        hb = expect("HEARTBEAT")
        assert hb.get_srcSystem() == 42 and hb.type == mavlink.MAV_TYPE_QUADROTOR and not hb.base_mode & 128
        status = expect("SYS_STATUS")
        assert status.battery_remaining == 100 and status.onboard_control_sensors_health & 0x23 == 0x23

        plan = [(mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 20), (mavlink.MAV_CMD_NAV_WAYPOINT, 80, 0, 25),
                (mavlink.MAV_CMD_NAV_WAYPOINT, 80, 80, 30), (mavlink.MAV_CMD_NAV_LAND, 0, 80, 0)]
        assert command(mavlink.MAV_CMD_MISSION_START) == mavlink.MAV_RESULT_DENIED  # nothing uploaded, not armed
        gcs.mav.mission_count_send(42, 1, len(plan))
        for _ in plan:
            req = expect("MISSION_REQUEST_INT")
            cmd, north, east, height = plan[req.seq]
            lat = lat0 + north / EARTH_RADIUS * 180 / math.pi
            lon = lon0 + east / (EARTH_RADIUS * math.cos(math.radians(lat0))) * 180 / math.pi
            gcs.mav.mission_item_int_send(42, 1, req.seq, mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, cmd, int(req.seq == 0), 1,
                                          0, 0, 0, 0, round(lat * 1e7), round(lon * 1e7), height)
        assert expect("MISSION_ACK").type == mavlink.MAV_MISSION_ACCEPTED

        assert command(mavlink.MAV_CMD_MISSION_START) == mavlink.MAV_RESULT_DENIED  # not armed yet
        assert command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1) == mavlink.MAV_RESULT_ACCEPTED
        assert command(mavlink.MAV_CMD_MISSION_START) == mavlink.MAV_RESULT_ACCEPTED

        targets, reached, peak, landed = [(80, 0, 25), (80, 80, 30), (0, 80, 30)], 0, 0.0, False
        while not landed:
            m = gcs.recv_match(type=["GLOBAL_POSITION_INT", "HEARTBEAT"], blocking=True, timeout=10)
            assert m is not None, "the vehicle stopped talking"
            if m.get_type() == "HEARTBEAT":
                landed = reached == len(targets) and not m.base_mode & 128  # disarmed once the flight is over
                continue
            north, east = local(m)
            height = m.relative_alt / 1e3
            peak = max(peak, height)
            if reached < len(targets):
                n, e, h = targets[reached]
                if math.hypot(north - n, east - e) < 4 and abs(height - h) < 3:
                    reached += 1
        assert peak < 34
        assert math.hypot(north - 0, east - 80) < 4 and height < 0.5  # on the ground at the land point
        assert command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1) == mavlink.MAV_RESULT_DENIED  # one flight per run

        gcs.mav.mission_request_list_send(42, 1)  # the plan downloads back as sent
        assert expect("MISSION_COUNT").count == len(plan)
    finally:
        sim.kill()
    out = sim.communicate(timeout=30)[0]
    assert "flight over: completed" in out, out
    assert "mission_end = land" in out and "waypoints = " in out, out


def test_a_plan_the_simulator_refuses_fails_and_the_link_stays_up(tmp_path):
    """Some checks need the ground loaded, after the plan has parsed. They must not end the program."""
    scenario = tmp_path / "beyond.cfg"
    scenario.write_text("map_source = atlas:mission-bay\nsurvey = 100 0 40000 100\nsurvey_spacing = 100\n")
    port = free_port(socket.SOCK_DGRAM)
    gcs = mavutil.mavlink_connection(f"udpin:127.0.0.1:{port}", source_system=255, source_component=190)
    sim = subprocess.Popen([str(find_sim("kestrel_mavlink")), "--autopilot", "--scenario", str(scenario), "--gcs", f"127.0.0.1:{port}",
                            "--seconds", "600"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def command(cmd, *params):
        gcs.mav.command_long_send(42, 1, cmd, 0, *(list(params) + [0.0] * 7)[:7])
        ack = gcs.recv_match(type="COMMAND_ACK", blocking=True, timeout=20)
        assert ack is not None, "the simulator stopped answering"
        return ack.result

    try:
        assert gcs.recv_match(type="HEARTBEAT", blocking=True, timeout=10) is not None
        assert command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1) == mavlink.MAV_RESULT_ACCEPTED
        assert command(mavlink.MAV_CMD_NAV_TAKEOFF) == mavlink.MAV_RESULT_FAILED
        assert command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0) == mavlink.MAV_RESULT_ACCEPTED  # still there
    finally:
        sim.kill()
    assert "cannot fly that plan" in sim.communicate(timeout=30)[0]  # too far, or no generated atlas on this machine


def test_a_command_whose_answer_is_lost_is_sent_again_and_done_once():
    with simulate(speed=8) as drone:
        receive, lost = drone.link.recv_match, []

        def lossy(**options):
            message = receive(**options)
            if message is not None and message.get_type() == "COMMAND_ACK" and message.command not in lost:
                lost.append(message.command)
                return None
            return message
        drone.link.recv_match, drone.timeout = lossy, 5.0
        drone.takeoff(15)  # done twice, the second would be refused: it is already flying
        assert lost == [mavlink.MAV_CMD_COMPONENT_ARM_DISARM, mavlink.MAV_CMD_NAV_TAKEOFF]
        # Marked as a repeat, but it asks for something else: that is a new command.
        drone.set_mode("hold")
        drone.link.mav.command_long_send(drone.system, drone.component, mavlink.MAV_CMD_DO_SET_MODE, 1, 1, 4, 5, 0, 0, 0, 0)
        drone.wait("HEARTBEAT", lambda m: m.custom_mode == 4 << 16 | 5 << 24)


def test_live_control_settings_and_fence_through_the_python_client():
    """kestrel_tools.drone against the real thing: steer it, change it, fence it, bring it home."""
    # Offboard control needs a setpoint every simulated second: 250 ms here, for a busy test machine.
    with simulate("wind_speed = 3\nfence_areas = out_circle -160 0 40", speed=4) as drone:
        with pytest.raises(Refused):
            drone.go(50, 0, 20, wait=False)  # still on the pad
        drone.takeoff(25)
        drone.go(60, 30, 30)
        assert math.dist(drone.position, (60, 30, 30)) < 6 and drone.mode == "hold"

        before = drone.position
        drone.move(4, 0, 1, seconds=8)
        moved = [b - a for a, b in zip(before, drone.position)]
        assert 24 < moved[0] < 42 and abs(moved[1]) < 4 and 4 < moved[2] < 12
        time.sleep(0.5)  # 2 s of flight
        with pytest.raises(Refused):
            drone.set_mode("offboard")  # nothing streaming any more

        # Live control that goes quiet ends in a hold within a second or so, not a fly-away.
        drone.send(velocity=(0, 5, 0))
        time.sleep(0.05)
        drone.command(mavlink.MAV_CMD_DO_SET_MODE, 1, 6, 0)
        start = drone.position[1]
        time.sleep(1.2)  # near 5 s of flight
        assert drone.position[1] - start < 20

        settings = drone.settings()
        assert len(settings) == 7 and settings["GF_RADIUS"] == 800
        drone.set("MIS_SPEED", 7)
        assert drone.get("MIS_SPEED") == 7
        with pytest.raises(Refused):
            drone.set("MIS_SPEED", 5000)
        assert drone.get("MIS_SPEED") == 7

        drone.fence([(-100, -100), (-100, 250), (250, 250), (250, -100)], outside=[[(20, 60), (20, 120), (60, 120), (60, 60)]])
        with pytest.raises(Refused):
            drone.go(400, 0, 30)
        drone.go(20, 160, 30)
        with pytest.raises(Refused):
            drone.fence([(0, 0), (1, 1)])  # two corners are no area
        with pytest.raises(Refused):
            drone.fence(circles=[(200000, 0, 50)])  # beyond the map: refused, and the old fence stays
        drone.fence()  # clearing it leaves the scenario's own area closed
        drone.go(60, 90, 30)
        with pytest.raises(Refused):
            drone.go(-160, 0, 30)
        drone.home()
        assert math.dist(drone.position, (0, 0, 0)) < 3


@pytest.mark.parametrize("frame, height, climbs_to", [
    (None, 518.0, 30), (None, 0.0, 40),  # a COMMAND_LONG is above sea level; without a height, the scenario's own
    (mavlink.MAV_FRAME_GLOBAL_INT, 518.0, 30), (mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, 30.0, 30),
])
def test_takeoff_climbs_to_the_height_asked_for_or_refuses(frame, height, climbs_to):
    """The default --origin is 488 m above sea level."""
    with simulate(speed=8) as drone:
        def takeoff(frame, height):
            drone.poll()
            to = drone.system, drone.component
            if frame is None:
                drone.link.mav.command_long_send(*to, mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, 0, height)
            else:
                drone.link.mav.command_int_send(*to, frame, mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, 0, 0, height)
            return drone.wait("COMMAND_ACK", lambda m: m.command == mavlink.MAV_CMD_NAV_TAKEOFF).result

        drone.arm()
        assert takeoff(None, 30.0) == mavlink.MAV_RESULT_DENIED  # far below the ground here
        assert takeoff(mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, -5.0) == mavlink.MAV_RESULT_DENIED
        assert takeoff(mavlink.MAV_FRAME_LOCAL_NED, 30.0) == mavlink.MAV_RESULT_UNSUPPORTED
        assert takeoff(frame, height) == mavlink.MAV_RESULT_ACCEPTED
        drone.until(lambda: drone.landed_state == 2, 120)
        time.sleep(0.5)  # 4 s of flight
        assert abs(drone.position[2] - climbs_to) < 1.5


def upload(drone, north, east, height, wait=0, climb=None):
    """A plan of one waypoint, after a take-off to `climb` if there is one. Kestrel's answer."""
    kind = mavlink.MAV_MISSION_TYPE_MISSION
    lat = drone.base[0] + math.degrees(north / EARTH_RADIUS)
    lon = drone.base[1] + math.degrees(east / (EARTH_RADIUS * math.cos(math.radians(drone.base[0]))))
    items = [(mavlink.MAV_CMD_NAV_TAKEOFF, 0, climb)] * (climb is not None) + [(mavlink.MAV_CMD_NAV_WAYPOINT, wait, height)]
    drone.link.mav.mission_count_send(drone.system, drone.component, len(items), kind)
    for k, (command, seconds, up) in enumerate(items):
        drone.wait("MISSION_REQUEST_INT", lambda m, k=k: m.seq == k)
        drone.link.mav.mission_item_int_send(drone.system, drone.component, k, mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, command,
                                             0, 1, seconds, 0, 0, 0, round(lat * 1e7), round(lon * 1e7), up, kind)
    return drone.wait("MISSION_ACK").type


def test_heights_below_the_safety_floor_are_refused_before_the_flight_and_in_it():
    with simulate(speed=8) as drone:
        assert upload(drone, 60, 0, 6) == mavlink.MAV_MISSION_INVALID
        with pytest.raises(Refused):
            drone.takeoff(6)
        drone.takeoff(20)
        with pytest.raises(Refused):
            drone.go(60, 0, 6)
        drone.go(60, 0, 9)


def test_mission_mode_flies_the_plan_uploaded_last():
    with simulate(speed=8) as drone:
        drone.takeoff(20)
        drone.go(60, 0, 20)
        assert upload(drone, 0, 80, 20) == mavlink.MAV_MISSION_ACCEPTED
        drone.command(mavlink.MAV_CMD_DO_SET_MODE, 1, 4, 4)  # auto, mission
        drone.until(lambda: math.dist(drone.position, (0, 80, 20)) < 6, 120)


def test_going_home_by_itself_shows_as_the_mode_and_uses_the_height_set_last():
    with simulate(speed=8) as drone:
        drone.takeoff(20)
        drone.go(150, 0, 20)
        drone.set("MIS_ALTITUDE", 45)
        drone.set("BAT_RESERVE", 99)  # low battery, says its own rule
        drone.until(lambda: drone.mode == "return", 60)
        drone.until(lambda: drone.position[2] > 40, 120)


def test_what_is_refused_changes_nothing_and_what_is_accepted_is_done():
    with simulate(speed=8) as drone:
        assert upload(drone, 60, 0, 20, wait=5) == mavlink.MAV_MISSION_UNSUPPORTED  # it would not wait there
        drone.set("MIS_ALTITUDE", 25)
        drone.arm()
        drone.command(mavlink.MAV_CMD_NAV_TAKEOFF)  # without a height: the one just set
        drone.until(lambda: abs(drone.position[2] - 25) < 1.5 and drone.landed_state == 2, 120)
        with pytest.raises(Refused):
            drone.command(mavlink.MAV_CMD_DO_REPOSITION, 3, place=(drone.base[0] + 1.0, drone.base[1], 25))  # past the fence, at 3 m/s
        assert drone.get("MIS_SPEED") == 10
        drone.land(wait=False)
        with pytest.raises(Refused):
            drone.home(wait=False)  # it is coming down here


def test_heights_are_above_the_pad_where_it_lies_on_a_hill():
    with simulate("terrain_amplitude = 30\nhome = 300 200\nfence_radius = 900", speed=8) as drone:  # 17 m over the map's origin
        home = drone.wait("HOME_POSITION")
        assert home.z < -10 and abs(home.altitude * 1e-3 - 488 + home.z) < 0.01
        assert abs(drone.wait("GLOBAL_POSITION_INT").relative_alt) < 500  # mm
        assert upload(drone, 60, 0, 6) == mavlink.MAV_MISSION_INVALID  # below the safety floor, though 23 m over the origin
        assert upload(drone, 60, 0, 20, climb=6) == mavlink.MAV_MISSION_INVALID
        with pytest.raises(Refused):
            drone.set("MIS_ALTITUDE", 6)
        drone.set("MIS_ALTITUDE", 25)
        with pytest.raises(Refused):
            drone.takeoff(6)
        drone.takeoff(20)
        assert abs(drone.wait("GLOBAL_POSITION_INT").relative_alt * 1e-3 - 20) < 2
        drone.go(60, 0, 30)
        assert abs(drone.wait("GLOBAL_POSITION_INT").relative_alt * 1e-3 - 30) < 2
        assert drone.get("MIS_ALTITUDE") == pytest.approx(25, abs=0.01)
        assert upload(drone, 0, 60, 22) == mavlink.MAV_MISSION_ACCEPTED
        drone.command(mavlink.MAV_CMD_DO_SET_MODE, 1, 4, 4)
        drone.until(lambda: math.dist(drone.position, (0, 60, 22)) < 6, 120)
        drone.set_mode("hold")
        drone.command(mavlink.MAV_CMD_DO_SET_MODE, 1, 6, 0, first=lambda: drone.send(position=(20, 60, 25)))
        for _ in range(40):
            drone.send(position=(20, 60, 25))
            drone.poll()
            time.sleep(0.05)
        assert math.dist(drone.position, (20, 60, 25)) < 4


def test_what_it_would_do_otherwise_is_refused():
    with simulate(speed=8) as drone:
        drone.takeoff(20)
        for kind in (2, 3):  # climbing and descending
            with pytest.raises(Refused):
                drone.command(mavlink.MAV_CMD_DO_CHANGE_SPEED, kind, 1.5, -1)
        assert drone.get("MIS_SPEED") == 10
        drone.command(mavlink.MAV_CMD_DO_CHANGE_SPEED, 1, 6, -1)
        assert drone.get("MIS_SPEED") == 6
        with pytest.raises(Refused):
            drone.command(mavlink.MAV_CMD_NAV_LAND, place=(drone.base[0] + 0.001, drone.base[1], 0))
        drone.poll()
        drone.link.mav.command_int_send(drone.system, drone.component, mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, mavlink.MAV_CMD_NAV_LAND,
                                        0, 0, 0, 0, 0, 0, 2**31 - 1, 2**31 - 1, 0)  # no place
        assert drone.wait("COMMAND_ACK", lambda m: m.command == mavlink.MAV_CMD_NAV_LAND).result == mavlink.MAV_RESULT_ACCEPTED


def test_a_refused_mission_leaves_live_control_alone():
    with simulate(speed=4) as drone:
        drone.takeoff(20)
        assert upload(drone, 0, 0, 1200) == mavlink.MAV_MISSION_INVALID  # no scenario flies that high

        def east():
            drone.send(velocity=(0, 3, 0))
        drone.command(mavlink.MAV_CMD_DO_SET_MODE, 1, 6, 0, first=east)
        with pytest.raises(Refused, match="DENIED"):  # so there is no plan to start
            drone.command(mavlink.MAV_CMD_MISSION_START, first=east)
        start = drone.position[1]
        for _ in range(30):  # 6 s of flight
            east()
            time.sleep(0.05)
        assert drone.mode == "offboard" and drone.position[1] - start > 8


KEY = hashlib.sha256(b"kestrel test key, not a real one").digest()
WRONG_KEY = hashlib.sha256(b"an attacker's guess").digest()


@pytest.mark.parametrize("signed", [False, True], ids=["signing-off", "signing-on"])
def test_command_link_attacks_get_through_unsigned_and_signing_stops_them(tmp_path, signed):
    """Injection, replay and a GCS-ID hijack against --autopilot. Without signing each one is obeyed;
    with --signing-key each is dropped and counted, and pymavlink's own signing interoperates."""
    gcs_port, port = free_port(socket.SOCK_DGRAM), free_port(socket.SOCK_DGRAM)
    args = [str(find_sim("kestrel_mavlink")), "--autopilot", "--gcs", f"127.0.0.1:{gcs_port}", "--port", str(port), "--speed", "20",
            "--seconds", "600"]
    if signed:
        (tmp_path / "key").write_text(KEY.hex() + "\n")
        args += ["--signing-key", str(tmp_path / "key")]
    gcs = mavutil.mavlink_connection(f"udpin:127.0.0.1:{gcs_port}", source_system=255, source_component=190)
    if signed:
        gcs.setup_signing(KEY)  # pymavlink's signing: it drops whatever Kestrel sends unless Kestrel's signatures verify
    sim = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def attacker(sysid, compid, key=None):
        a = mavutil.mavlink_connection(f"udpin:127.0.0.1:{free_port(socket.SOCK_DGRAM)}", source_system=sysid, source_component=compid)
        to = ("127.0.0.1", port)  # send straight to Kestrel (udpout would bind that very port on Windows)
        a.last_address = to
        if hasattr(a, "clients"):  # newer pymavlink sends to the peers it has heard from
            a.clients.add(to)
            a.clients_last_alive[to] = time.time()
        if key:
            a.setup_signing(key, allow_unsigned_callback=lambda *_: True)
        return a

    def answer(conn, kind, timeout=1.5):
        return conn.recv_match(type=kind, blocking=True, timeout=timeout)

    def drain(conn):  # read the telemetry piled up unread: a full socket buffer (Linux) would drop the next reply
        while conn.recv_match(blocking=False) is not None:
            pass

    def command(conn, cmd, *params, timeout=10):
        drain(conn)
        conn.mav.command_long_send(42, 1, cmd, 0, *(list(params) + [0.0] * 7)[:7])
        return answer(conn, "COMMAND_ACK", timeout)

    def obeyed(ack):  # what each attack shows: obeyed without signing, never even answered with it
        return ack is not None and ack.result == mavlink.MAV_RESULT_ACCEPTED

    arm, disarm = mavlink.MAV_CMD_COMPONENT_ARM_DISARM, (mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0)
    try:
        assert answer(gcs, "HEARTBEAT", 10) is not None  # signed: Kestrel's signature checked by pymavlink
        captured = gcs.mav.command_long_encode(42, 1, arm, 0, 1, 0, 0, 0, 0, 0, 0).pack(gcs.mav)  # signed by pymavlink
        drain(gcs)
        gcs.write(captured)
        assert obeyed(answer(gcs, "COMMAND_ACK", 10))  # signed: pymavlink's signature checked by Kestrel
        assert obeyed(command(gcs, *disarm))

        # (b) Replay: the ground station's own arm command, captured off the air and sent again.
        replayer = attacker(66, 190)
        replayer.write(captured)
        assert obeyed(answer(replayer, "COMMAND_ACK")) != signed
        assert obeyed(command(gcs, *disarm))  # takes the link back, if it was lost

        # (a) Injection from a second ground station: a mission upload with no key, an arm with the wrong one.
        injector = attacker(66, 190)
        injector.mav.mission_count_send(42, 1, 1)
        assert (answer(injector, "MISSION_REQUEST_INT") is not None) != signed
        forger = attacker(67, 190, WRONG_KEY)
        assert obeyed(command(forger, arm, 1, timeout=1.5)) != signed

        # (c) Hijack: someone takes the ground station's system ID and disarms; without signing the
        # vehicle obeys and sends its telemetry to the hijacker from then on.
        assert obeyed(command(gcs, arm, 1))
        hijacker = attacker(255, 190)
        assert obeyed(command(hijacker, *disarm, timeout=1.5)) != signed
        assert (answer(hijacker, "HEARTBEAT") is not None) != signed

        # Rejections, by reason, in SYS_STATUS: errors_count1 unsigned, 2 bad signature, 3 replay.
        drain(gcs)  # what follows is from after the attacks
        gcs.mav.mission_request_list_send(42, 1)  # takes the link back without signing
        want = (2, 1, 1) if signed else (0, 0, 0)
        for _ in range(50):
            status = answer(gcs, "SYS_STATUS", 10)
            got = (status.errors_count1, status.errors_count2, status.errors_count3)
            if got == want:
                break
        assert got == want and status.errors_comm == sum(want)
        heartbeat = answer(gcs, "HEARTBEAT", 10)
        assert bool(heartbeat.base_mode & 128) == signed  # still armed only if the hijacker's disarm was refused
        if signed:
            assert gcs.mav.signing.goodsig_count > 0 and gcs.mav.signing.badsig_count == 0
    finally:
        sim.kill()
    out = sim.communicate(timeout=30)[0]
    for reason in ("unsigned", "bad signature", "replay"):
        assert (f": {reason}" in out) == signed, out
