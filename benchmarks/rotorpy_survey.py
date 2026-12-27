"""RotorPy on the survey the way its examples fly: a minimum-snap trajectory and its SE(3) controller on the true state.

The trajectory has a point every 10 m. Over legs of 120 m its polynomials lose their precision and the plan runs hundreds of
metres off, or finds no solution. It has no take-off of its own, so it starts at height and at cruise speed, before the first corner.

    python benchmarks/rotorpy_survey.py OUT
"""
import sys
import time

import numpy as np
from rotorpy.controllers.quadrotor_control import SE3Control
from rotorpy.environments import Environment
from rotorpy.trajectories.minsnap import MinSnap
from rotorpy.vehicles.multirotor import Multirotor
from rotorpy.wind.default_winds import ConstantWind
from rotorpy.world import World

from flights import DT, HOVER, KM, KT, MISSION, save
from rotorpy_plant import FLIP, PARAMS

S = MISSION["survey"]

if __name__ == "__main__":
    corners = np.array([[0, 0, -S["height_m"]]] + [[n, e, -S["height_m"]] for n, e in S["waypoints"]], float) * FLIP
    points = np.vstack([corners[:1]] + [a + (b - a) * np.linspace(0, 1, 1 + max(1, round(np.linalg.norm(b - a) / 10)))[1:, None]
                                        for a, b in zip(corners[:-1], corners[1:])])
    cruise = [S["speed_m_s"] * (b - a) / np.linalg.norm(b - a) for a, b in ((points[0], points[1]), (points[-2], points[-1]))]
    plan = MinSnap(points, v_avg=S["speed_m_s"], v_max=3 * S["speed_m_s"], v_start=cruise[0], v_end=cruise[1], verbose=False)
    start = {"x": points[0], "v": cruise[0], "q": np.array([0, 0, 0, 1.0]), "w": np.zeros(3), "wind": np.zeros(3), "rotor_speeds": np.full(4, HOVER)}
    wind = np.array([0.0, S["wind_toward_east_m_s"], 0.0]) * FLIP
    env = Environment(Multirotor(PARAMS, start), SE3Control(PARAMS), plan, wind_profile=ConstantWind(*wind), sim_rate=1 / DT,
                      world=World.empty((-500, 500, -500, 500, -500, 500)))
    began = time.perf_counter()
    result = env.run(t_final=float(plan.t_keyframes[-1]), use_mocap=False, terminate=False, plot=False, verbose=False)
    wall = time.perf_counter() - began
    t, x, n = result["time"], result["state"]["x"] * FLIP, result["state"]["rotor_speeds"]
    joules = np.concatenate([[0], np.cumsum(np.diff(t) * KM * KT * (n[1:]**3).sum(1))])
    rows = np.column_stack([t, x, joules / 3600])[::round(0.2 / DT)]
    save(sys.argv[1], "RotorPy", "survey", ["t", "n", "e", "d", "wh"], rows.round(3).tolist(), wall_s=wall, outcome=str(result["exit"]))
    print(f"{t[-1]:.0f} s of flight in {wall:.0f} s, {result['exit']}")
