"""Kestrel's mission logic flying PX4 through its offboard interface, on Kestrel's physics.

    PYTHONPATH=tools:build python3 tools/px4_companion_check.py <PX4-Autopilot folder> <kestrel_mavlink binary>

The aircraft is PX4 SITL as in px4_mavlink_check.py. This script plays the person with the transmitter: it
arms, takes off and selects Offboard with PX4's own commander. kestrel_tools.companion then flies a survey
round a closed area. Half-way the "pilot" takes over for a while and hands back. Passes if the survey is
flown, the closed area kept clear in Kestrel's truth log, and PX4 touches down by the launch point and disarms.
"""

import csv
import math
import os
import subprocess
import sys
import time

from px4_mavlink_check import BUILD, LOGS, SIM, px4

from kestrel_tools.companion import Companion
from pymavlink import mavutil

PLAN = """survey = 25 -25 105 25
survey_spacing = 25
altitude = 20
cruise_speed = 6
fence_radius = 300
no_fly_zones = 65 0 8
"""


def main():
    os.makedirs(LOGS, exist_ok=True)
    truth_csv = f"{LOGS}/companion_truth.csv"
    logs = [open(f"{LOGS}/companion_{n}.log", "w") for n in ("sim", "px4")]
    sim = subprocess.Popen([SIM, "--speed", "2", "--log", truth_csv], stdout=logs[0], stderr=subprocess.STDOUT)
    env = dict(os.environ, PX4_SYS_AUTOSTART="10016", HEADLESS="1")
    autopilot = subprocess.Popen([f"{BUILD}/bin/px4", "-d", f"{BUILD}/etc"], cwd=f"{BUILD}/rootfs", env=env, stdout=logs[1], stderr=subprocess.STDOUT)
    said, now = [], [0.0]

    def say(line):
        said.append(line)
        print(f"[{now[0]:6.1f}] {line}", flush=True)

    class Link:
        """PX4's onboard link, which also keeps PX4's clock: the flight runs on simulated time."""
        def __init__(self):
            self.inner = mavutil.mavlink_connection("udpin:0.0.0.0:14540", source_system=1, source_component=191)
            self.mav, self.messages = self.inner.mav, self.inner.messages

        def recv_match(self, blocking=False):
            m = self.inner.recv_match(blocking=blocking)
            if m is not None and m.get_srcSystem() == 1 and hasattr(m, "time_boot_ms"):
                now[0] = max(now[0], m.time_boot_ms / 1e3)
            return m

    craft = Companion(Link(), PLAN, say=say, clock=lambda: now[0])

    def until(done, wall, what):
        end = time.time() + wall
        while not done():
            assert time.time() < end, what
            craft.step()
            time.sleep(0.01)

    try:
        until(lambda: None not in (craft.position, craft.mode, craft.sigma, craft.battery), 180, "PX4 never reported everything the companion needs")
        for name, value in [("COM_RC_IN_MODE", "4"), ("NAV_RCL_ACT", "0"), ("NAV_DLL_ACT", "0"), ("COM_DISARM_PRFLT", "-1"), ("MIS_TAKEOFF_ALT", "20")]:
            px4("param", "set", name, value)
        until(lambda: craft.gps >= 3 and not craft.checks(), 60, f"not ready: {craft.checks()}")
        print(craft.summary(), flush=True)
        for _ in range(20):
            px4("commander", "arm", check=False)
            t = time.time()
            while time.time() - t < 3 and not craft.armed:
                craft.step()
                time.sleep(0.01)
            if craft.armed:
                break
        assert craft.armed, "PX4 refused to arm"
        px4("commander", "takeoff")
        until(lambda: craft.position[2] < -18.5, 60, "no climb")
        assert not craft.had_control, "it took control before the pilot gave it"
        px4("commander", "mode", "offboard")
        until(lambda: craft.flying, 20, "PX4 did not enter Offboard")
        until(lambda: sum("waypoint" in s for s in said) >= 2, 120, "the survey did not get going")
        px4("commander", "mode", "auto:loiter")  # the pilot takes over
        until(lambda: not craft.flying, 10, "it did not notice the pilot")
        held = now[0]
        until(lambda: now[0] > held + 8, 60, "the clock stopped")
        assert not craft.flying and not craft.in_control(), "it took control back"
        px4("commander", "mode", "offboard")
        until(lambda: craft.done, 300, "the flight did not finish")
        assert craft.surveyed, "the survey was not finished"
        landed = now[0]
        until(lambda: now[0] > landed + 1, 60, "the clock stopped")  # the truth log, at 10 Hz, sees the disarm too
    finally:
        for proc in (autopilot, sim):
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
        for f in logs:
            f.close()

    rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open(truth_csv))]
    ground = rows[0]["down"]
    aloft = [r for r in rows if ground - r["down"] > 15]
    closest = min(math.hypot(r["north"] - 65, r["east"]) for r in aloft)
    far = max(r["north"] for r in aloft)
    last = max(i for i, r in enumerate(rows) if ground - r["down"] > 0.3)
    touchdown = rows[last + 1]  # not the last row: PX4 can slide the aircraft on this simple ground before it disarms
    end = math.hypot(touchdown["north"], touchdown["east"])
    print(f"truth: reached {far:.0f} m north, {closest:.1f} m from the middle of the closed area (radius 8 m), touched down {end:.2f} m from launch")
    assert far > 100 and closest > 8 and end < 2, "the flight was not the plan's"
    assert rows[-1]["armed"] == 0, "the truth log does not end disarmed"
    print("PX4 companion check passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print(f"FAILED: {e}\n---- PX4 log (tail)")
        print("".join(open(f"{LOGS}/companion_px4.log").readlines()[-80:]))
        sys.exit(1)
