"""Simulated seconds per wall second of one drone near a hover, each simulator stepping itself at the mission's 4 ms.

    python benchmarks/speed.py OUT kestrel|kestrel_simple|rotorpy|gazebo|airsim

Run one at a time on a quiet machine. Loading is not counted.
"""
import sys
import time

import numpy as np

from flights import DT, HOVER, save

PLANTS = {"kestrel": ("kestrel_plant", "Kestrel"), "kestrel_simple": ("kestrel_plant", "KestrelSimple"), "rotorpy": ("rotorpy_plant", "RotorPy"),
          "gazebo": ("gazebo_plant", "Gazebo"), "airsim": ("airsim_plant", "AirSim")}

if __name__ == "__main__":
    module, cls = PLANTS[sys.argv[2]]
    plant = getattr(__import__(module), cls)()
    speeds, second = np.full(4, 1.002 * HOVER), round(1 / DT)
    plant.coast(speeds, second)
    simulated, start = 0, time.perf_counter()
    while (wall := time.perf_counter() - start) < 10.0:
        plant.coast(speeds, second)
        simulated += 1
    plant.close()
    save(sys.argv[1], plant.name, "speed", ["simulated_s", "wall_s"], [[simulated, round(wall, 3)]])
    print(f"{plant.name}: {simulated / wall:.0f} x real time", flush=True)
