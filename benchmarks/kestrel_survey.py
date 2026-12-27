"""Kestrel's own autopilot on the survey: its navigation filter, mission logic and controller, in one kestrel_sim process a flight.

    python benchmarks/kestrel_survey.py OUT
"""
import math
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from flights import AIR, G, HOVER, KM, KT, MASS, MISSION, save
from kestrel_plant import AIRFRAME, Kestrel, KestrelRotorPy
from kestrel_tools import runner

S = MISSION["survey"]
X, C = S["sensors"], MISSION["gps_loss"]["camera_velocity"]
BATTERY_WH = 100
HOVER_W = 4 * KM * KT * HOVER**3  # what turning the rotors takes in a hover
IDEAL_W = (MASS * G) ** 1.5 / (2 * 1.225 * math.pi * AIR["rotor_diameter_m"]**2) ** 0.5  # and the least that could hold it up
CONFIG = AIRFRAME + f"""waypoints = {', '.join(f'{n} {e} {S["height_m"]}' for n, e in S["waypoints"])}
mission_end = hold
duration = 260
altitude = {S['height_m']}
cruise_speed = {S['speed_m_s']}
wind_speed = {S['wind_toward_east_m_s']}
wind_from = 270
wind_gust = 0
terrain_amplitude = 0
battery_wh = {BATTERY_WH}
hover_w = {HOVER_W}
efficiency = 1
rotor_merit = {IDEAL_W / HOVER_W}
accel_noise = {X['accel_m_s2']}
gyro_noise = {X['gyro_rad_s']}
accel_bias0 = 0
gyro_bias0 = 0
baro_sigma = {X['baro_m']}
gps_sigma_h = {X['gps_h_m']}
gps_sigma_v = {X['gps_v_m']}
gps_velocity = 1
gps_vel_sigma = {X['gps_velocity_m_s']}
vo_delay = {C['delay_s']}
vo_sigma = {C['noise_m_s']}
vo_bias_sigma = {C['bias_m_s']}
vo_bias_tau = {C['bias_time_s']}
vo_scale_sigma = {C['scale']}
"""


def flight(seed, folder, extra):
    path = Path(folder) / "survey.cfg"
    path.write_text(CONFIG + extra, encoding="utf-8")
    return runner.run(str(path), seed, Path(folder))


def rows(run, every):
    """Truth, estimate and energy used, `every` telemetry rows (0.1 s)."""
    c = run.col
    return np.column_stack([c("t"), c("px"), c("py"), c("pz"), c("ex"), c("ey"), c("ez"), BATTERY_WH / 100 * (c("battery")[0] - c("battery"))])[::every].round(3).tolist()


def corner_time(run, index):
    """When Kestrel itself, by its own estimate, first reached a corner after the one before."""
    n, e = S["waypoints"][index]
    after = corner_time(run, index - 1) if index else 0.0
    t = run.col("t")
    near = (np.hypot(run.col("ex") - n, run.col("ey") - e) < S["reached_m"]) & (t > after)
    return float(t[np.argmax(near)]) if near.any() else None


def lose_gps(job):
    """The same seed twice: to see when it reaches the corner, then with GPS gone from that moment on."""
    plant, seed, out = job
    with tempfile.TemporaryDirectory() as folder:
        lost = corner_time(flight(seed, folder, plant.extra), MISSION["gps_loss"]["after_waypoint"] - 1)
        run = flight(seed, folder, plant.extra + f"gps_outages = {lost}-1000\n")
    done = corner_time(run, len(S["waypoints"]) - 1) if run.summary["outcome"] == "timeout" else None  # timeout: it holds at the end
    save(out, plant.name, f"gps_loss-seed{seed}", COLUMNS, rows(run, 5), gps_lost_s=lost, done_s=done, outcome=run.summary["outcome"],
         events=[f"{e['t']:.1f} {e['kind']} {e['detail']}" for e in run.events][:40])


COLUMNS = ["t", "n", "e", "d", "en", "ee", "ed", "wh"]

if __name__ == "__main__":
    out = sys.argv[1]
    plants = (Kestrel, KestrelRotorPy)
    for plant in plants:
        with tempfile.TemporaryDirectory() as folder:
            start = time.perf_counter()
            run = flight(1, folder, plant.extra)
            save(out, plant.name, "survey", COLUMNS, rows(run, 2), wall_s=time.perf_counter() - start)
    with ProcessPoolExecutor() as pool:
        list(pool.map(lose_gps, [(plant, seed, out) for plant in plants for seed in range(1, MISSION["gps_loss"]["seeds"] + 1)]))
