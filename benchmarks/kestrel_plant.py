"""Kestrel's rotor model as a benchmark plant, through its Python module. Needs kestrel_py on PYTHONPATH."""
import numpy as np

from flights import AIR, DT, G, HOVER, INERTIA, KD, KT, MASS, State, fly_all

AIRFRAME = f"""rotor_model = 1
mass_kg = {MASS}
inertia = {' '.join(map(str, INERTIA))}
arm_m = {AIR['arm_xy_m'] * 2**0.5}
rotor_radius_m = {AIR['rotor_diameter_m'] / 2}
rotor_height_m = {AIR['rotor_height_m']}
yaw_moment = {AIR['torque_m']}
thrust_to_weight = {4 * KT * AIR['max_rotor_rad_s']**2 / (MASS * G)}
motor_tau = {AIR['motor_tau_s']}
drag_k = {4 * KD * HOVER / MASS}
body_cda = 0 0 0
"""
# Still air but for the mission's own wind, no ground effect, and a battery that stays full, since no other simulator here has these.
STILL = "wind_speed = 0\nwind_gust = 0\nterrain_amplitude = 0\nground_effect = 0\nbattery_drain_hover = 0\nbattery_drain_speed2 = 0\ngyro_noise = 1e-9\ngyro_bias0 = 0\ngyro_bias_rw = 0\n"


class Kestrel:
    """As it comes: blade-element thrust that changes with the air, over the airframe's own rotor drag."""
    name, extra = "Kestrel", ""

    def __init__(self, wind=None):
        import kestrel_py
        blow = f"wind_changes = {wind[1]} 180@{wind[0]}\n" if wind else ""
        self.world = kestrel_py.World(AIRFRAME + STILL + self.extra + blow, 1, [(0.0, 0.0)], round(1 / DT))
        self.full = AIR["max_rotor_rad_s"] ** 2

    def step(self, speeds):
        s = self.world.step([list(np.clip(speeds**2 / self.full, 0.0, 1.0))], 1, True)[0]
        return State(np.array(s["truth"]), np.array(s["velocity"]), np.array(s["quaternion"]), np.array(s["gyro"]))

    def coast(self, speeds, steps):
        self.world.step([list(np.clip(speeds**2 / self.full, 0.0, 1.0))], steps, True)

    def close(self):
        pass


class KestrelSimple(Kestrel):
    """Its simple rotors: thrust is what was asked for, and drag acts at the centre of mass."""
    name, extra = "Kestrel-simple", "rotor_aero = 0\n"


class KestrelRotorPy(Kestrel):
    """With RotorPy's rotor equations, which are the textbook's: what is left is how well Kestrel solves them."""
    name, extra = "Kestrel-RotorPy", "rotor_aero = 2\n"


if __name__ == "__main__":
    import sys
    for plant in (Kestrel, KestrelSimple, KestrelRotorPy):
        fly_all(plant, sys.argv[1])
