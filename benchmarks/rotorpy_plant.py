"""RotorPy's Multirotor as a benchmark plant: its default integrator (scipy's RK45) and its aerodynamics on."""
import numpy as np
from rotorpy.vehicles.multirotor import Multirotor

from flights import AIR, DT, INERTIA, KD, KM, KT, MASS, ROTORS, SPIN, TAU, State, fly_all

FLIP = np.array([1.0, -1.0, -1.0])  # RotorPy's x forward, y left, z up to north, east, down and back

PARAMS = {
    "mass": MASS, "Ixx": INERTIA[0], "Iyy": INERTIA[1], "Izz": INERTIA[2], "Ixy": 0.0, "Iyz": 0.0, "Ixz": 0.0,
    "num_rotors": 4, "rotor_radius": AIR["rotor_diameter_m"] / 2,
    "rotor_pos": {f"r{i + 1}": r * FLIP for i, r in enumerate(ROTORS)}, "rotor_directions": -SPIN, "rI": np.zeros(3),
    "c_Dx": 0.0, "c_Dy": 0.0, "c_Dz": 0.0,
    "k_eta": KT, "k_m": KM * KT, "k_d": KD, "k_z": 0.0, "k_h": 0.0, "k_flap": 0.0,
    "tau_m": TAU, "rotor_speed_min": 0.0, "rotor_speed_max": AIR["max_rotor_rad_s"], "motor_noise_std": 0.0,
}


class RotorPy:
    """With the airframe's figures. It has no inflow figure (`k_z`) for this airframe, so that term is off."""
    name, params = "RotorPy", PARAMS

    def __init__(self, wind=None):
        self.wind, self.t = wind, 0.0
        self.vehicle = Multirotor(self.params, aero=True)
        self.state = {"x": np.zeros(3), "v": np.zeros(3), "q": np.array([0.0, 0, 0, 1]), "w": np.zeros(3), "wind": np.zeros(3), "rotor_speeds": np.zeros(4)}

    def step(self, speeds):
        if self.wind and self.t >= self.wind[0] - 1e-9:
            self.state["wind"] = np.array([self.wind[1], 0.0, 0.0])
        self.state = s = self.vehicle.step(self.state, {"cmd_motor_speeds": speeds}, DT)
        self.t += DT
        x, y, z, w = s["q"]
        return State(s["x"] * FLIP, s["v"] * FLIP, np.array([w, x, -y, -z]), s["w"] * FLIP)

    def coast(self, speeds, steps):
        for _ in range(steps):
            self.step(speeds)

    def close(self):
        pass


class RotorPyInflow(RotorPy):
    """The same with inflow, taking the ratio of `k_z` to `k_d` from RotorPy's own Hummingbird."""
    name, params = "RotorPy-inflow", {**PARAMS, "k_z": KD * 2.32e-04 / 1.19e-04}


if __name__ == "__main__":
    import sys
    for plant in (RotorPy, RotorPyInflow):
        fly_all(plant, sys.argv[1])
