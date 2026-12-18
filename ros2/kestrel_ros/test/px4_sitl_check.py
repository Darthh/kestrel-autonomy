"""Flies PX4's SIH simulator on Kestrel's estimate with GPS denied, and checks it against SIH's truth.

Run by px4_sitl.sh once PX4, the XRCE-DDS agent and the bridge are up:
  1. take off to 15 m on GPS with EKF2 ignoring Kestrel, and check Kestrel against the truth;
  2. switch on EKF2's external-vision position and velocity fusion in the hover, and fly the
     first leg of a lawnmower on GPS;
  3. deny GPS (SIH's receiver reports no fix, to EKF2 and Kestrel alike), fly the other legs
     and back to launch with EKF2 aided by Kestrel alone, and land.
Positions are compared as displacement since arming, so each estimator's own origin cancels.
"""

import math
import subprocess
import sys
import time

import rclpy
from px4_msgs.msg import (EstimatorStatusFlags, VehicleCommand, VehicleCommandAck, VehicleLocalPosition,
                         VehicleOdometry, VehicleStatus)
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy

EARTH_RADIUS = 6371000.0  # m, PX4's CONSTANTS_RADIUS_OF_EARTH
# Lawnmower legs as (north, east) from launch, m: three 40 m lanes 20 m apart, then home.
# The first leg is flown on GPS; GPS is denied once PX4 holds at its end.
LEGS = [(40, 0), (40, 20), (0, 20), (0, 40), (40, 40), (0, 0)]


def px4(*args):
    subprocess.run([f"{sys.argv[1]}/px4-{args[0]}", *args[1:]], check=True, timeout=30)


class Check:
    def __init__(self, node):
        qos = QoSProfile(reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST, depth=10)
        self.node = node
        self.ekf = self.kestrel = self.truth = self.flags = None
        self.armed = self.failsafe = False
        self.nav_state = self.ack = None
        self.ev_vel_fused = False
        self.samples = []  # (EKF2 position, velocity, Kestrel position, velocity, truth position, velocity, phase)
        self.phase = 1
        self.kestrel_msgs = 0
        self.command = node.create_publisher(VehicleCommand, "/fmu/in/vehicle_command", 10)
        node.create_subscription(VehicleCommandAck, "/fmu/out/vehicle_command_ack", self.on_ack, qos)
        node.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position", self.on_ekf, qos)
        node.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position_groundtruth", self.on_truth, qos)
        node.create_subscription(VehicleOdometry, "/fmu/in/vehicle_visual_odometry", self.on_kestrel, qos)
        node.create_subscription(EstimatorStatusFlags, "/fmu/out/estimator_status_flags", self.on_flags, qos)
        node.create_subscription(VehicleStatus, "/fmu/out/vehicle_status", self.on_status, qos)

    def on_ekf(self, m):
        self.ekf = m
        if self.armed and self.kestrel is not None and self.truth is not None:
            self.samples.append(((m.x, m.y, m.z), (m.vx, m.vy, m.vz), *self.kestrel, *self.truth, self.phase))

    def on_truth(self, m):
        self.truth = ((m.x, m.y, m.z), (m.vx, m.vy, m.vz))

    def on_kestrel(self, m):
        self.kestrel_msgs += 1
        self.kestrel = (tuple(m.position), tuple(m.velocity))

    def on_flags(self, m):
        self.flags = m
        if self.armed and m.cs_ev_vel:
            self.ev_vel_fused = True

    def on_status(self, m):
        self.armed = m.arming_state == VehicleStatus.ARMING_STATE_ARMED
        self.failsafe |= self.armed and m.failsafe
        self.nav_state = m.nav_state

    def on_ack(self, m):
        if m.command == VehicleCommand.VEHICLE_CMD_DO_REPOSITION and (m.target_system, m.target_component) == (1, 1):
            self.ack = m

    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(self.node, timeout_sec=0.05)

    def fly_to(self, north, east, timeout=45.0):
        """Keep one absolute target and one deadline, even if DDS loses the command."""
        e, (x0, y0, _) = self.ekf, self.samples[0][0]
        assert math.isfinite(e.ref_lat) and math.isfinite(e.ref_lon), "EKF2 has no global reference"
        m = VehicleCommand()
        m.command = VehicleCommand.VEHICLE_CMD_DO_REPOSITION
        m.param1 = -1.0  # default cruise speed
        m.param2 = 1.0  # switch to Hold and fly there
        m.param4 = m.param7 = math.nan  # keep yaw handling and altitude
        m.param5 = e.ref_lat + math.degrees((x0 + north) / EARTH_RADIUS)
        m.param6 = e.ref_lon + math.degrees((y0 + east) / (EARTH_RADIUS * math.cos(math.radians(e.ref_lat))))
        m.target_system = m.target_component = m.source_system = m.source_component = 1
        m.from_external = True
        start = time.monotonic()
        initial = math.hypot(e.x - x0 - north, e.y - y0 - east)
        attempts = 0
        ack = None
        distance = initial
        while time.monotonic() - start < timeout:
            assert self.armed and not self.failsafe, f"PX4 stopped flying: armed={self.armed}, failsafe={self.failsafe}"
            # Commander acknowledges the mode switch. Navigator applies the target separately.
            # Reassert it only if the aircraft hasn't started the leg.
            if attempts < 3 and time.monotonic() - start >= attempts * 4 and initial - distance < 1.0:
                attempts += 1
                print(f"Target ({north}, {east}) m, attempt {attempts}, previous ack={ack}, distance={distance:.1f} m")
                m.timestamp = self.ekf.timestamp  # SIH time, shared with the bridge
                self.ack = ack = None
                self.command.publish(m)
            self.spin(0.5)
            if self.ack is not None and self.ack.timestamp >= m.timestamp:
                ack = self.ack.result
                if ack not in (VehicleCommandAck.VEHICLE_CMD_RESULT_ACCEPTED, VehicleCommandAck.VEHICLE_CMD_RESULT_IN_PROGRESS,
                               VehicleCommandAck.VEHICLE_CMD_RESULT_TEMPORARILY_REJECTED):
                    raise AssertionError(f"PX4 rejected target ({north}, {east}) m: result={ack}")
            p = self.ekf
            distance = math.hypot(p.x - x0 - north, p.y - y0 - east)
            speed = math.hypot(p.vx, p.vy)
            if p.xy_valid and p.v_xy_valid and distance < 1.5 and speed < 0.5:
                print(f"Reached ({north}, {east}) m, ack={ack}, distance={distance:.2f} m, speed={speed:.2f} m/s")
                return time.monotonic() - start
        raise AssertionError(f"PX4 did not reach ({north}, {east}) m within {timeout:.0f} s: "
                             f"ack={ack}, nav_state={self.nav_state}, distance={distance:.1f} m, speed={speed:.2f} m/s")


def main():
    rclpy.init()
    node = rclpy.create_node("kestrel_px4_check")
    c = Check(node)
    spin = c.spin

    # PX4's estimator converges and starts publishing its attitude, which the bridge aligns from;
    # how long that takes varies, so wait for the bridge rather than a fixed time.
    waited = 0
    while c.kestrel_msgs <= 100 and waited < 120:
        spin(5)
        waited += 5
    assert c.kestrel_msgs > 100, f"bridge published only {c.kestrel_msgs} estimates in {waited} s"
    assert c.truth is not None, "PX4 does not publish SIH's ground truth over DDS (see px4.yml)"
    spin(10)  # let the aligned filter settle on the ground
    for name, value in [("EKF2_EV_CTRL", "0"), ("EKF2_EV_DELAY", "0"), ("MIS_TAKEOFF_ALT", "15"), ("COM_RC_IN_MODE", "4"),
                        ("NAV_RCL_ACT", "0"), ("NAV_DLL_ACT", "0"), ("COM_DISARM_PRFLT", "-1")]:
        px4("param", "set", name, value)
    # Preflight checks pass once PX4's own estimate has settled; keep asking for up to a minute.
    for _ in range(12):
        px4("commander", "arm")
        spin(5)
        if c.armed:
            break
    assert c.armed, "PX4 refused to arm"
    px4("commander", "takeoff")
    spin(30)
    assert c.samples and c.samples[0][4][2] - c.truth[0][2] > 10.0, "PX4 did not climb before the survey"
    c.phase = 2
    px4("param", "set", "EKF2_EV_CTRL", "5")  # EKF2 fuses Kestrel's horizontal position and velocity
    spin(10)
    legs = [c.fly_to(*LEGS[0])]
    c.phase = 3
    px4("param", "set", "SIM_GPS_USED", "0")  # SIH's receiver loses its fix: no GPS for anyone
    spin(10)
    gps_off = c.flags is not None and not c.flags.cs_gps
    legs += [c.fly_to(n, e) for n, e in LEGS[1:]]
    ev_only = c.flags is not None and not c.flags.cs_gps and c.flags.cs_ev_pos and c.flags.cs_ev_vel
    px4("commander", "land")
    land_start = time.monotonic()
    while c.armed and time.monotonic() - land_start < 120:
        spin(1)
    land_s = time.monotonic() - land_start
    node.destroy_node()
    rclpy.shutdown()

    assert len(c.samples) > 200, f"only {len(c.samples)} samples while armed"
    rms = lambda xs: math.sqrt(sum(x * x for x in xs) / len(xs)) if xs else float("nan")  # noqa: E731
    p0, _, k0, _, t0, _, _ = c.samples[0]

    def h_err(est, est0, truth):
        return math.hypot(est[0] - est0[0] - truth[0] + t0[0], est[1] - est0[1] - truth[1] + t0[1])

    report = {}
    for phase in (1, 2, 3):
        rows = [s for s in c.samples if s[6] == phase]
        kh = [h_err(k, k0, t) for _, _, k, _, t, _, _ in rows]
        eh = [h_err(p, p0, t) for p, _, _, _, t, _, _ in rows]
        kv = [math.dist(kv, tv) for _, _, _, kv, _, tv, _ in rows]
        kz = max((abs(k[2] - k0[2] - t[2] + t0[2]) for _, _, k, _, t, _, _ in rows), default=math.nan)
        ez = max((abs(p[2] - p0[2] - t[2] + t0[2]) for p, _, _, _, t, _, _ in rows), default=math.nan)
        report[phase] = (len(rows), rms(kh), max(kh, default=math.nan), rms(eh), max(eh, default=math.nan), rms(kv), kz, ez)
    climb = max(t0[2] - t[2] for *_, t, _, _ in c.samples)
    t_end = c.samples[-1][4]
    landed_off = math.hypot(t_end[0] - t0[0], t_end[1] - t0[1])
    labels = {1: "GPS, EKF2 ignoring Kestrel", 2: "GPS, EKF2 fusing Kestrel", 3: "GPS denied, EKF2 fusing Kestrel"}
    for phase, (n, krms, kmax, erms, emax, kvel, kz, ez) in report.items():
        print(f"{labels[phase]}: {n} samples; horizontal error vs truth, Kestrel RMS {krms:.2f} m (max {kmax:.2f}), "
              f"EKF2 RMS {erms:.2f} m (max {emax:.2f}); Kestrel velocity RMS {kvel:.2f} m/s; "
              f"worst height error Kestrel {kz:.2f} m, EKF2 {ez:.2f} m")
    p_end = c.samples[-1][0]
    print(f"climb {climb:.1f} m; legs {', '.join(f'{s:.0f}' for s in legs)} s; landed {landed_off:.2f} m from launch; "
          f"disarmed {not c.armed} {land_s:.0f} s after the land command, at truth height {t0[2] - t_end[2]:.2f} m "
          f"(EKF2 {p0[2] - p_end[2]:.2f} m); EKF2: GPS off {gps_off}, EV only {ev_only}, "
          f"EV velocity fused {c.ev_vel_fused}; failsafe {c.failsafe}")
    assert climb > 10.0, "the vehicle did not take off"
    assert c.ev_vel_fused, "EKF2 never fused Kestrel's velocity"
    assert gps_off and ev_only, "EKF2 was not navigating on Kestrel alone after GPS was denied"
    assert not c.failsafe, "PX4 entered a failsafe"
    assert not c.armed, "PX4 did not land and disarm"
    assert report[1][1] < 2.0, "Kestrel's position disagrees with the truth on GPS"
    for phase in (1, 2, 3):
        assert report[phase][5] < 0.75, f"phase {phase}: Kestrel's velocity disagrees with the truth"
    # GPS-denied bounds, about twice the measured runs (worst 2.1-4.5 m after about 180 m on VO,
    # landed 1.8-4.1 m off, height within 1.1 m; see README): VO dead reckoning drifts with
    # distance, mostly from the camera's scale error, while the barometer holds height.
    assert report[3][2] < 8.0 and report[3][4] < 8.0, "horizontal error exceeded 8 m with GPS denied"
    assert landed_off < 8.0, "PX4 landed more than 8 m from launch"
    assert report[3][6] < 3.0 and report[3][7] < 3.0, "height error exceeded 3 m with GPS denied"
    print("PX4 SITL check passed")


if __name__ == "__main__":
    main()
