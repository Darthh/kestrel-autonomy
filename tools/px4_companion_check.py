"""Kestrel's mission logic flying PX4 through its offboard interface, on Kestrel's physics.

    python3 tools/px4_companion_check.py <PX4-Autopilot folder> <kestrel_mavlink binary>

The aircraft is PX4 SITL as in px4_mavlink_check.py. This script plays the person with the transmitter: it
arms, takes off and selects Offboard with PX4's own commander, and watches PX4 on its ground station link.
kestrel_pilot, from the folder of kestrel_mavlink, then flies a survey round a closed area. Half-way the
"pilot" takes over for a while and hands back. Passes if the survey is flown, the closed area kept clear in
Kestrel's truth log, and PX4 touches down by the launch point and disarms.
"""

import csv
import math
import os
import subprocess
import sys
import threading
import time

from px4_mavlink_check import BUILD, LOGS, SIM, Px4, px4
from pymavlink import mavutil

PLAN = """survey = 25 -25 105 25
survey_spacing = 25
altitude = 20
cruise_speed = 6
fence_radius = 300
no_fly_zones = 65 0 8
"""
HOLD = 4 << 16 | 3 << 24  # PX4's custom_mode
PILOT = os.path.join(os.path.dirname(os.path.abspath(SIM)), "kestrel_pilot")


def main():
    os.makedirs(LOGS, exist_ok=True)
    truth_csv, plan = f"{LOGS}/companion_truth.csv", f"{LOGS}/companion_plan.cfg"
    with open(plan, "w") as f:
        f.write(PLAN)
    logs = [open(f"{LOGS}/companion_{n}.log", "w") for n in ("sim", "px4")]
    sim = subprocess.Popen([SIM, "--speed", "2", "--log", truth_csv], stdout=logs[0], stderr=subprocess.STDOUT)
    env = dict(os.environ, PX4_SYS_AUTOSTART="10016", HEADLESS="1")
    autopilot = subprocess.Popen([f"{BUILD}/bin/px4", "-d", f"{BUILD}/etc"], cwd=f"{BUILD}/rootfs", env=env, stdout=logs[1], stderr=subprocess.STDOUT)
    pilot = [PILOT, "--connect", "udpin:127.0.0.1:14540", "--plan", plan]
    running, said = [autopilot, sim], []
    heard = lambda words: sum(words in line for line in said)  # noqa: E731

    def watch(out, p):
        for line in out:
            said.append(line.rstrip())
            print(f"[{p.t:6.1f}] {said[-1]}", flush=True)

    try:
        end = time.time() + 180
        while (ready := subprocess.run([*pilot, "--check"], capture_output=True, text=True, timeout=60)).returncode != 0:
            assert time.time() < end, f"not ready: {ready.stdout}{ready.stderr}"
            time.sleep(1)
        print(ready.stdout, flush=True)
        p = Px4(14550)
        assert p.pump(60, until=lambda: p.z is not None, wall_limit=60), "PX4 says nothing on its ground station link"
        p.link.mav.heartbeat_send(mavutil.mavlink.MAV_TYPE_GCS, mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0)
        for name, value in [("COM_RC_IN_MODE", "4"), ("NAV_RCL_ACT", "0"), ("NAV_DLL_ACT", "0"), ("COM_DISARM_PRFLT", "-1"), ("MIS_TAKEOFF_ALT", "20")]:
            px4("param", "set", name, value)
        flight = subprocess.Popen([*pilot, "--simulator"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        running.insert(0, flight)
        threading.Thread(target=watch, args=(flight.stdout, p), daemon=True).start()
        for _ in range(20):
            px4("commander", "arm", check=False)
            if p.pump(6, until=lambda: p.armed):
                break
        assert p.armed, "PX4 refused to arm"
        px4("commander", "takeoff")
        # The take-off must be over: PX4 goes to Hold when it ends, even if Offboard was selected that instant.
        assert p.pump(120, until=lambda: p.z < -15 and p.mode == HOLD), "no climb"
        assert not heard("Kestrel has control"), "it took control before the pilot gave it"
        px4("commander", "mode", "offboard")
        assert p.pump(40, until=lambda: heard("Kestrel has control.")), "PX4 did not enter Offboard"
        assert p.pump(240, until=lambda: heard("waypoint") >= 2), "the survey did not get going"
        px4("commander", "mode", "auto:loiter")  # the pilot takes over
        assert p.pump(20, until=lambda: heard("The pilot has control")), "it did not notice the pilot"
        p.pump(8)
        assert not heard("control again"), "it took control back"
        px4("commander", "mode", "offboard")
        assert p.pump(600, until=lambda: flight.poll() is not None), "the flight did not finish"
        assert flight.returncode == 0 and heard("the plan is complete"), "the survey was not finished"
        p.pump(1)  # the truth log, at 10 Hz, sees the disarm too
    finally:
        for proc in running:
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
    end = math.hypot(rows[-1]["north"], rows[-1]["east"])
    print(f"truth: reached {far:.0f} m north, {closest:.1f} m from the middle of the closed area (radius 8 m), came to rest {end:.2f} m from launch")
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
