"""Flies PX4's SIH simulator with Kestrel's PX4 bridge running, and checks the bridge.

Run by px4_sitl.sh once PX4, the XRCE-DDS agent and the bridge are up. It sets PX4 to fuse
external-vision velocity, arms, takes off to 15 m, hovers, lands, and then checks:
  - the bridge published Kestrel's estimate at a useful rate,
  - Kestrel's displacement and velocity since arming match PX4's own estimate,
  - PX4's EKF2 reported fusing the external-vision velocity while airborne.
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
        self.samples = []  # (PX4 position, PX4 velocity, Kestrel position, Kestrel velocity)
        self.kestrel_msgs = 0
        node.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position", self.on_px4, qos)
        node.create_subscription(VehicleOdometry, "/fmu/in/vehicle_visual_odometry", self.on_kestrel, qos)
        node.create_subscription(EstimatorStatusFlags, "/fmu/out/estimator_status_flags", self.on_flags, qos)
        node.create_subscription(VehicleStatus, "/fmu/out/vehicle_status", self.on_status, qos)

    def on_px4(self, m):
        self.px4_pos = ((m.x, m.y, m.z), (m.vx, m.vy, m.vz))
        if self.armed and self.kestrel is not None:
            self.samples.append((*self.px4_pos, *self.kestrel))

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

    spin(20)  # PX4's estimator converges; the bridge starts publishing
    assert c.kestrel_msgs > 100, f"bridge published only {c.kestrel_msgs} estimates"
    for name, value in [("EKF2_EV_CTRL", "4"), ("EKF2_EV_DELAY", "0"), ("MIS_TAKEOFF_ALT", "15"), ("COM_RC_IN_MODE", "4"),
                        ("NAV_RCL_ACT", "0"), ("NAV_DLL_ACT", "0"), ("COM_DISARM_PRFLT", "-1")]:
        px4("param", "set", name, value)
    px4("commander", "arm")
    spin(2)
    px4("commander", "takeoff")
    spin(40)
    px4("commander", "land")
    spin(30)
    node.destroy_node()
    rclpy.shutdown()

    assert len(c.samples) > 200, f"only {len(c.samples)} samples while armed"
    p0, _, k0, _ = c.samples[0]
    dpos = [math.dist([a - b for a, b in zip(p, p0)], [a - b for a, b in zip(k, k0)]) for p, _, k, _ in c.samples]
    dvel = [math.dist(v, kv) for _, v, _, kv in c.samples]
    rms = lambda xs: math.sqrt(sum(x * x for x in xs) / len(xs))  # noqa: E731
    climb = max(-p[2] + p0[2] for p, _, _, _ in c.samples)
    print(f"samples {len(c.samples)}, climb {climb:.1f} m, displacement RMS {rms(dpos):.2f} m (max {max(dpos):.2f}), "
          f"velocity RMS {rms(dvel):.2f} m/s, EKF2 fused EV velocity: {c.ev_vel_fused}")
    assert climb > 10.0, "the vehicle did not take off"
    assert rms(dpos) < 1.5, "Kestrel's displacement disagrees with PX4's"
    assert rms(dvel) < 0.5, "Kestrel's velocity disagrees with PX4's"
    assert c.ev_vel_fused, "EKF2 never fused Kestrel's velocity"
    print("PX4 SITL check passed")


if __name__ == "__main__":
    main()
