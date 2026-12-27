"""The physics half of the benchmark: one airframe, one controller and one set of flights for every simulator.

A simulator joins with a class that has `step(speeds)` (four rotor speeds in rad/s, held for one step of the mission) and
returns a State. Rotors are numbered clockwise from the front right, and even ones turn counter-clockwise. `Textbook` is the
reference: the rigid body, rotors and drag that every simulator here says it has, integrated finely.
"""
from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np

HERE = Path(__file__).resolve().parent
MISSION = json.loads((HERE / "mission.json").read_text(encoding="utf-8"))
AIR = MISSION["airframe"]
DT, G = MISSION["step_s"], MISSION["gravity"]
MASS, INERTIA = AIR["mass_kg"], np.array(AIR["inertia"])
A, H = AIR["arm_xy_m"], AIR["rotor_height_m"]
ROTORS = np.array([[A, A, -H], [-A, A, -H], [-A, -A, -H], [A, -A, -H]])
SPIN = np.array([1.0, -1.0, 1.0, -1.0])  # yaw torque of each rotor, positive to the right
KT, KM, KD, TAU = AIR["thrust_n_per_rad2"], AIR["torque_m"], AIR["rotor_drag_n_per_rad_m"], AIR["motor_tau_s"]
HOVER = math.sqrt(MASS * G / 4 / KT)  # rad/s
# Thrust and torques from the thrust of each rotor, and back.
WRENCH = np.array([np.ones(4), -ROTORS[:, 1], ROTORS[:, 0], KM * SPIN])
MIX = np.linalg.inv(WRENCH)


class State(NamedTuple):
    p: np.ndarray  # m, north east down
    v: np.ndarray  # m/s
    q: np.ndarray  # w x y z, body to north east down
    w: np.ndarray  # rad/s, body


def matrix(q):
    w, x, y, z = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)], [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)],
                     [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]])


class Textbook:
    """Newton and Euler for a rigid body, thrust with the square of rotor speed, a first-order motor, and rotor drag that
    grows with rotor speed and the air across the disc. Fourth-order Runge-Kutta at half the mission's step."""
    name = "Textbook"

    def __init__(self, wind=None):
        self.wind, self.t = wind, 0.0  # wind: (second it starts, m/s toward the north)
        self.x = np.concatenate([np.zeros(6), [1.0, 0, 0, 0], np.zeros(3), np.full(4, HOVER)])

    def rate(self, x, speeds, air):
        R = matrix(x[6:10])
        w, n = x[10:13], x[13:]
        local = R.T @ (x[3:6] - air) + np.cross(w, ROTORS)
        force = -KD * n[:, None] * local * (1.0, 1.0, 0.0)
        force[:, 2] = -KT * n * n
        torque = np.cross(ROTORS, force).sum(0)
        torque[2] += KM * KT * (SPIN * n * n).sum()
        a, b, c, d = x[6:10]
        turn = 0.5 * np.array([-b*w[0]-c*w[1]-d*w[2], a*w[0]+c*w[2]-d*w[1], a*w[1]-b*w[2]+d*w[0], a*w[2]+b*w[1]-c*w[0]])
        return np.concatenate([x[3:6], R @ force.sum(0) / MASS + (0, 0, G), turn,
                               (torque - np.cross(w, INERTIA * w)) / INERTIA, (speeds - n) / TAU])

    def step(self, speeds, substeps=2):
        air = np.array([self.wind[1] if self.wind and self.t >= self.wind[0] - 1e-9 else 0.0, 0.0, 0.0])
        h, x = DT / substeps, self.x
        for _ in range(substeps):
            k1 = self.rate(x, speeds, air)
            k2 = self.rate(x + h/2*k1, speeds, air)
            k3 = self.rate(x + h/2*k2, speeds, air)
            k4 = self.rate(x + h*k3, speeds, air)
            x = x + h/6 * (k1 + 2*k2 + 2*k3 + k4)
            x[6:10] /= np.linalg.norm(x[6:10])
        self.x, self.t = x, self.t + DT
        return State(x[:3], x[3:6], x[6:10], x[10:13])

    def close(self):
        pass


def control(state: State, p, v, a, total=None):
    """Rotor speeds that fly to a position, velocity and acceleration with the nose north. Textbook cascaded gains, the same
    for every simulator and chosen once for this airframe: 1 rad/s in position, 8 rad/s in attitude, damping 0.7 to 1. It knows
    nothing of drag, so what drag does shows in the flight."""
    want = a + 1.0 * (p - state.p) + 2.0 * (v - state.v) - (0.0, 0.0, G)  # thrust per mass
    R = matrix(state.q)
    down = -want / np.linalg.norm(want)
    right = np.cross(down, (1.0, 0.0, 0.0))
    right /= np.linalg.norm(right)
    Rd = np.column_stack([np.cross(right, down), right, down])
    E = 0.5 * (Rd.T @ R - R.T @ Rd)
    error = np.array([E[2, 1], E[0, 2], E[1, 0]])
    torque = INERTIA * (-np.array([64.0, 64.0, 9.0]) * error - np.array([14.0, 14.0, 6.0]) * state.w)
    thrust = -MASS * want @ R[:, 2] if total is None else total
    return np.sqrt(np.clip(MIX @ np.concatenate([[thrust], torque]), 0.0, KT * AIR["max_rotor_rad_s"]**2) / KT)


def figure_eight(t, shape):
    """Position, velocity and acceleration from the middle of a figure eight that starts from rest over its first lap."""
    w, L, W = 2 * math.pi / shape["lap_s"], shape["length_m"], shape["width_m"]
    lap = shape["lap_s"]
    s, ds, dds = (t*t / (2*lap), t / lap, 1 / lap) if t < lap else (t - lap/2, 1.0, 0.0)
    f = np.array([L * math.sin(w*s), W / 2 * math.sin(2*w*s), 0.0])
    df = np.array([L * w * math.cos(w*s), W * w * math.cos(2*w*s), 0.0])
    ddf = np.array([-L * w*w * math.sin(w*s), -2 * W * w*w * math.sin(2*w*s), 0.0])
    return f, df * ds, ddf * ds * ds + df * dds


def cases():
    """Every physics flight: its name, seconds, wind, and what to command t seconds after the start, given where it started."""
    M = MISSION["physics"]
    zero = np.zeros(3)

    def thrust_steps(t, state, home):
        share = [s for at, s in M["climb_descent"]["thrust"] if t >= at - 1e-9][-1]
        return np.full(4, HOVER * math.sqrt(share))

    def speed(vector):
        vector = np.array(vector)
        return lambda t, state, home: control(state, home + vector * t, vector, zero)

    out = {
        "hover": (M["hover"]["seconds"], 0.0, lambda t, state, home: np.full(4, HOVER)),
        "climb_descent": (M["climb_descent"]["seconds"], 0.0, thrust_steps),
        "speed_step": (M["speed_step"]["seconds"], 0.0, speed([M["speed_step"]["speed"], 0.0, 0.0])),
        "wind": (M["wind"]["seconds"], M["wind"]["wind_toward_north"], lambda t, state, home: control(state, home, zero, zero)),
        "figure_eight": (M["figure_eight"]["seconds"], 0.0,
                         lambda t, state, home: control(state, home + (e := figure_eight(t, M["figure_eight"]))[0], e[1], e[2])),
    }
    for v in M["climb"]["speeds"]:
        out[f"climb_{v:g}"] = (M["climb"]["seconds"], 0.0, speed([0.0, 0.0, -v]))
    return out


def fly(plant_class, name):
    """Fly one case and return its rows, relative to where it started: t, position, velocity, quaternion, rotor speeds asked for."""
    seconds, wind, command = cases()[name]
    M, zero = MISSION["physics"], np.zeros(3)
    lead = M["lead_in_s"]
    up, climb = np.array([0.0, 0.0, -M["height_m"]]), M["climb_out_s"]
    plant = plant_class(wind=(lead, wind) if wind else None)
    try:
        state = plant.step(np.zeros(4))
        for k in range(1, round(lead / DT)):  # climb gently, then settle over the start
            s = min(1.0, k * DT / climb)
            moving = s < 1.0
            state = plant.step(control(state, s*s*(3 - 2*s) * up, moving * 6*s*(1 - s) / climb * up, moving * (6 - 12*s) / climb**2 * up))
        home, rows = state.p.copy(), []
        for k in range(round(seconds / DT) + 1):
            speeds = command(k * DT, state, home)
            if k % 50 == 0:  # five rows a second
                rows.append([round(float(x), d) for x, d in zip((k * DT, *(state.p - home), *state.v, *state.q, *speeds), DIGITS)])
            state = plant.step(speeds)
        return rows
    finally:
        plant.close()


def save(folder, simulator, case, columns, rows, **facts):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{simulator}.{case}.json").write_text(
        json.dumps({"simulator": simulator, "case": case, "columns": columns, **facts, "rows": rows}, separators=(",", ":")) + "\n", encoding="utf-8")


DIGITS = [3] + [6] * 3 + [4] * 3 + [6] * 4 + [2] * 4
PHYSICS_COLUMNS = ["t", "n", "e", "d", "vn", "ve", "vd", "qw", "qx", "qy", "qz", "r1", "r2", "r3", "r4"]


def fly_all(plant_class, folder, workers=None):
    """Every case, each in a process of its own. Nothing is timed here, so they may share the machine."""
    with ProcessPoolExecutor(workers) as pool:
        for name, rows in zip(cases(), pool.map(fly, [plant_class] * len(cases()), cases())):
            save(folder, plant_class.name, name, PHYSICS_COLUMNS, rows)


if __name__ == "__main__":
    import sys
    fly_all(Textbook, sys.argv[1] if len(sys.argv) > 1 else HERE.parent / "runs/simulators")
