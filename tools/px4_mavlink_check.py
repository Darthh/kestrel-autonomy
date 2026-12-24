"""PX4 SITL flying Kestrel's physics over the MAVLink HIL protocol: arm, take off, hover, land.

    python3 tools/px4_mavlink_check.py <PX4-Autopilot folder> <kestrel_mavlink binary>

Starts kestrel_mavlink (TCP 4560, lockstep, as fast as PX4 keeps up) and PX4 SITL with the
none_iris airframe (an external MAVLink simulator, as Gazebo Classic and jMAVSim are), flies with
PX4's own commander and watches PX4 on its onboard MAVLink link (UDP 14540). Passes if PX4 arms,
climbs to its take-off height, holds it and lands and disarms, with Kestrel's truth log agreeing.
PX4's clock is the simulator's (lockstep), so PX4's time_boot_ms and the truth log's t are one clock.
"""

import csv
import math
import os
import subprocess
import sys
import time

os.environ["MAVLINK20"] = "1"
from pymavlink import mavutil  # noqa: E402

PX4_DIR, SIM = sys.argv[1], sys.argv[2]
BUILD = f"{PX4_DIR}/build/px4_sitl_default"
LOGS = os.environ.get("LOGS", "/tmp/px4_mavlink_logs")
TAKEOFF = 10.0


def px4(*args, check=True):
    return subprocess.run([f"{BUILD}/bin/px4-{args[0]}", *args[1:]], check=check, timeout=60, capture_output=True, text=True)


class Px4:
    """PX4's state as one of its MAVLink links reports it, on PX4's (simulated) clock: the onboard link unless told otherwise."""

    def __init__(self, port=14540):
        self.link = mavutil.mavlink_connection(f"udpin:0.0.0.0:{port}")
        self.t = 0.0  # s, PX4 time
        self.z = None
        self.armed = False
        self.mode = 0  # PX4's custom_mode
        self.track = []  # (t, z) while armed

    def pump(self, sim_seconds, until=lambda: False, wall_limit=600):
        start, wall = self.t, time.time()
        while not until():
            if self.t - start > sim_seconds or time.time() - wall > wall_limit:
                return False
            m = self.link.recv_match(blocking=True, timeout=1)
            if m is None or m.get_srcSystem() != 1:
                continue
            kind = m.get_type()
            if hasattr(m, "time_boot_ms"):
                self.t = max(self.t, m.time_boot_ms / 1e3)
            if kind == "LOCAL_POSITION_NED":
                self.z = m.z
                if self.armed:
                    self.track.append((self.t, m.z))
            elif kind == "HEARTBEAT" and m.autopilot == mavutil.mavlink.MAV_AUTOPILOT_PX4:
                self.armed = bool(m.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
                self.mode = m.custom_mode
            elif kind == "STATUSTEXT":
                print(f"[PX4 t={self.t:.1f}] {m.text}", flush=True)
        return True


def main():
    os.makedirs(LOGS, exist_ok=True)
    sim_log = open(f"{LOGS}/kestrel_mavlink.log", "w")
    px4_log = open(f"{LOGS}/px4.log", "w")
    truth_csv = f"{LOGS}/truth.csv"
    sim = subprocess.Popen([SIM, "--speed", "0", "--log", truth_csv], stdout=sim_log, stderr=subprocess.STDOUT)
    env = dict(os.environ, PX4_SYS_AUTOSTART="10016", HEADLESS="1")  # 10016_none_iris
    autopilot = subprocess.Popen([f"{BUILD}/bin/px4", "-d", f"{BUILD}/etc"], cwd=f"{BUILD}/rootfs", env=env, stdout=px4_log,
                                 stderr=subprocess.STDOUT)
    wall0 = time.time()
    try:
        p = Px4()
        assert p.pump(60, until=lambda: p.z is not None, wall_limit=180), "PX4 never reported a local position"
        for name, value in [("COM_RC_IN_MODE", "4"), ("NAV_RCL_ACT", "0"), ("NAV_DLL_ACT", "0"), ("COM_DISARM_PRFLT", "-1"),
                            ("MIS_TAKEOFF_ALT", str(TAKEOFF))]:
            px4("param", "set", name, value)
        for _ in range(12):  # preflight checks pass once the estimator has settled
            px4("commander", "arm", check=False)
            if p.pump(5, until=lambda: p.armed):
                break
        assert p.armed, "PX4 refused to arm"
        px4("commander", "takeoff")
        assert p.pump(60, until=lambda: p.z < -(TAKEOFF - 1.0)), f"no climb to {TAKEOFF} m (PX4 z = {p.z})"
        p.pump(5)  # settle
        hover_from = p.t
        p.pump(15)
        hover_to = p.t
        px4("commander", "land")
        assert p.pump(90, until=lambda: not p.armed), "PX4 did not land and disarm"
        p.pump(2)
        wall = time.time() - wall0
        print(f"PX4 flew {p.t:.0f} s of simulated time in {wall:.0f} s of wall clock", flush=True)
    finally:
        for proc in (autopilot, sim):
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
        sim_log.close()
        px4_log.close()
        print(open(f"{LOGS}/kestrel_mavlink.log").read())

    rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open(truth_csv))]
    ground = rows[0]["down"]
    height = lambda r: ground - r["down"]  # noqa: E731
    hover = [height(r) for r in rows if hover_from <= r["t"] <= hover_to]
    peak = max(height(r) for r in rows)
    mean = sum(hover) / len(hover)
    spread = max(abs(h - mean) for h in hover)
    # PX4's estimate against Kestrel's truth, at the same instants (one clock).
    truth_at = {round(r["t"], 1): height(r) for r in rows}
    gaps = [-z - truth_at[round(t, 1)] for t, z in p.track if round(t, 1) in truth_at]
    est_rms = math.sqrt(sum(g * g for g in gaps) / len(gaps))
    print(f"truth: peak {peak:.2f} m, hover {mean:.2f} m +- {spread:.2f} m over {hover_to - hover_from:.0f} s, final {height(rows[-1]):.2f} m; "
          f"PX4 height estimate vs truth RMS {est_rms:.2f} m over {len(gaps)} samples")
    assert abs(mean - TAKEOFF) < 1.5, "the hover is not at the take-off height"
    assert spread < 1.0, "the hover wanders"
    assert peak < TAKEOFF + 3.0, "overshoot"
    assert height(rows[-1]) < 0.2 and rows[-1]["armed"] == 0, "not landed and disarmed"
    assert est_rms < 1.5, "PX4's height estimate disagrees with Kestrel's truth"
    print("PX4 MAVLink HIL check passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print(f"FAILED: {e}")
        print("---- px4.log (tail)")
        print("".join(open(f"{LOGS}/px4.log").readlines()[-80:]))
        sys.exit(1)
