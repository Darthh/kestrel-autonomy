"""Simulated seconds per wall second of one drone near a hover, each simulator stepping itself at the mission's 4 ms.

    python benchmarks/speed.py OUT kestrel|kestrel_rotorpy|kestrel_simple|rotorpy|gazebo|airsim

Run one at a time on a quiet machine. Loading is not counted.
"""
import sys
import time

import numpy as np

from flights import DT, HOVER, save

PLANTS = {"kestrel": ("kestrel_plant", "Kestrel"), "kestrel_rotorpy": ("kestrel_plant", "KestrelRotorPy"),
          "kestrel_simple": ("kestrel_plant", "KestrelSimple"), "rotorpy": ("rotorpy_plant", "RotorPy"),
          "gazebo": ("gazebo_plant", "Gazebo")}
SECONDS = 10.0


def coast(plant):
    speeds, second = np.full(4, 1.002 * HOVER), round(1 / DT)
    plant.coast(speeds, second)
    simulated, start = 0, time.perf_counter()
    while (wall := time.perf_counter() - start) < SECONDS:
        plant.coast(speeds, second)
        simulated += 1
    plant.close()
    return simulated, wall


if __name__ == "__main__":
    out, what = sys.argv[1:]
    if what == "airsim":
        import airsim_plant
        name, (simulated, wall) = airsim_plant.AirSim.name, airsim_plant.free_run(np.full(4, 1.002 * HOVER), SECONDS)
    else:
        module, cls = PLANTS[what]
        plant = getattr(__import__(module), cls)()
        name, (simulated, wall) = plant.name, coast(plant)
    save(out, name, "speed", ["simulated_s", "wall_s"], [[round(simulated, 3), round(wall, 3)]])
    print(f"{name}: {simulated / wall:.0f} x real time", flush=True)
