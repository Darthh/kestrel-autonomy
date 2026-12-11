"""Flies PX4's SIH simulator with Kestrel's PX4 bridge running, and checks the bridge.

Run by px4_sitl.sh once PX4, the XRCE-DDS agent and the bridge are up. Kestrel has to prove
itself before PX4 relies on it:
  1. take off to 15 m with EKF2 ignoring Kestrel, and compare the two estimates (displacement
     since arming and velocity) through the climb and hover;
  2. switch on EKF2's external-vision velocity fusion while hovering, and check EKF2 fuses
     Kestrel's velocity and the two estimates still agree;
  3. land.
"""

import math
import subprocess
import sys
import time

import rclpy
from px4_msgs.msg import EstimatorStatusFlags, VehicleLocalPosition, VehicleOdometry, VehicleStatus
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy

PX4 = sys.argv[1]  # folder with the px4-* client commands


def px4(*args):
    subprocess.run([f"{PX4}/px4-{args[0]}", *args[1:]], check=True, timeout=30)


class Check:
    def __init__(self, node):
        qos = QoSProfile(reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST, depth=10)
        self.px4_pos = self.kestrel = None
        self.armed = False
        self.ev_vel_fused = False
        self.samples = []  # (PX4 position, PX4 velocity, Kestrel position, Kestrel velocity, phase)
        self.phase = 1
        self.kestrel_msgs = 0
        node.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position", self.on_px4, qos)
        node.create_subscription(VehicleOdometry, "/fmu/in/vehicle_visual_odometry", self.on_kestrel, qos)
        node.create_subscription(EstimatorStatusFlags, "/fmu/out/estimator_status_flags", self.on_flags, qos)
        node.create_subscription(VehicleStatus, "/fmu/out/vehicle_status", self.on_status, qos)

    def on_px4(self, m):
        self.px4_pos = ((m.x, m.y, m.z), (m.vx, m.vy, m.vz))
        if self.armed and self.kestrel is not None:
            self.samples.append((*self.px4_pos, *self.kestrel, self.phase))

    def on_kestrel(self, m):
        self.kestrel_msgs += 1
        self.kestrel = (tuple(m.position), tuple(m.velocity))

    def on_flags(self, m):
        if self.armed and m.cs_ev_vel:
            self.ev_vel_fused = True

    def on_status(self, m):
        self.armed = m.arming_state == VehicleStatus.ARMING_STATE_ARMED


def main():
    rclpy.init()
    node = rclpy.create_node("kestrel_px4_check")
    c = Check(node)

    def spin(seconds):
        end = time.time() + seconds
        while time.time() < end:
            rclpy.spin_once(node, timeout_sec=0.05)

    # PX4's estimator converges and starts publishing its attitude, which the bridge aligns from;
    # how long that takes varies, so wait for the bridge rather than a fixed time.
    waited = 0
    while c.kestrel_msgs <= 100 and waited < 120:
        spin(5)
        waited += 5
    assert c.kestrel_msgs > 100, f"bridge published only {c.kestrel_msgs} estimates in {waited} s"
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
    spin(35)
    c.phase = 2
    px4("param", "set", "EKF2_EV_CTRL", "4")  # now let EKF2 fuse Kestrel's velocity
    spin(20)
    c.phase = 3
    px4("commander", "land")
    spin(30)
    node.destroy_node()
    rclpy.shutdown()

    assert len(c.samples) > 200, f"only {len(c.samples)} samples while armed"
    rms = lambda xs: math.sqrt(sum(x * x for x in xs) / len(xs)) if xs else float("nan")  # noqa: E731
    p0, _, k0, _, _ = c.samples[0]
    report = {}
    for phase in (1, 2):
        rows = [s for s in c.samples if s[4] == phase]
        dpos = [math.dist([a - b for a, b in zip(p, p0)], [a - b for a, b in zip(k, k0)]) for p, _, k, _, _ in rows]
        dvel = [math.dist(v, kv) for _, v, _, kv, _ in rows]
        report[phase] = (len(rows), rms(dpos), max(dpos, default=float("nan")), rms(dvel))
    climb = max(-p[2] + p0[2] for p, _, _, _, _ in c.samples)
    for phase, label in ((1, "EKF2 ignoring Kestrel"), (2, "EKF2 fusing Kestrel's velocity")):
        n, pos, worst, vel = report[phase]
        print(f"{label}: {n} samples, displacement RMS {pos:.2f} m (max {worst:.2f}), velocity RMS {vel:.2f} m/s")
    print(f"climb {climb:.1f} m; EKF2 fused EV velocity: {c.ev_vel_fused}")
    assert climb > 10.0, "the vehicle did not take off"
    # Bounds with margin over measured runs (about 1.0-1.3 m and 0.2-0.55 m/s RMS): Kestrel's bridge
    # fuses GPS position only, with no GPS velocity or barometer, so the takeoff climb shows.
    # Displacement is a fair test only while the two estimators are independent (phase 1); once
    # EKF2 fuses Kestrel's velocity its local position can shift, so phase 2 checks velocity.
    assert report[1][1] < 2.0, "Kestrel's displacement disagrees with PX4's"
    for phase in (1, 2):
        assert report[phase][3] < 0.75, f"phase {phase}: Kestrel's velocity disagrees with PX4's"
    assert c.ev_vel_fused, "EKF2 never fused Kestrel's velocity"
    print("PX4 SITL check passed")


if __name__ == "__main__":
    main()
