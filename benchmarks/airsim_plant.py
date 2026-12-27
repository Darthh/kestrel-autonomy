"""Project AirSim's Fast Physics as a benchmark plant, and its Simple Flight controller on the survey.

    AIRSIM_RUNTIME=.../projectairsim-runtime python benchmarks/airsim_plant.py OUT physics|survey|survey_fast

Runs the Unreal-free `projectairsim-runtime`. Fast Physics has no rotor drag that grows with speed, only drag on the body's
sides with the square of it, so the sides are sized to give the airframe's drag at the mission's 5 m/s.
"""
import asyncio
import json
import math
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from flights import AIR, DT, HOVER, INERTIA, KD, KM, KT, MASS, MISSION, ROTORS, SPIN, TAU, State, fly_all, save

RHO, D = 1.225, AIR["rotor_diameter_m"]
SPEED = MISSION["physics"]["speed_step"]["speed"]
AREA = 4 * KD * HOVER / (0.5 * RHO * SPEED)  # m^2, with a drag coefficient of 1
NAMES = ["Prop_FR", "Prop_RR", "Prop_RL", "Prop_FL"]
S = MISSION["survey"]


def configs(folder, controller, wind=(0.0, 0.0), step_ns=1000, clock="steppable"):
    links = [{"name": "Frame", "inertial": {"mass": MASS, "inertia": dict(zip(("type", "ixx", "iyy", "izz"), ("matrix", *INERTIA))),
              "aerodynamics": {"drag-coefficient": 1.0, "type": "cross-section-areas-xyz", "cross-section-areas-xyz": f"{AREA} {AREA} 0"}},
              "collision": {"restitution": 0.1, "friction": 0.5}}]
    joints, rotors = [], []
    for name, r, spin in zip(NAMES, ROTORS, SPIN):
        at = {"xyz": " ".join(map(str, r)), "rpy-deg": "0 0 0"}
        links.append({"name": name, "inertial": {"origin": at, "mass": 0.0, "inertia": {"type": "point-mass"},
                      "aerodynamics": {"drag-coefficient": 0.0, "type": "cross-section-areas-xyz", "cross-section-areas-xyz": "0 0 0"}}})
        joints.append({"id": f"Frame_{name}", "type": "fixed", "parent-link": "Frame", "child-link": name, "axis": "0 0 1"})
        rotors.append({"name": f"{name}_actuator", "type": "rotor", "enabled": True, "parent-link": "Frame", "child-link": name, "origin": at,
                       "rotor-settings": {"turning-direction": "counter-clock-wise" if spin > 0 else "clock-wise", "normal-vector": "0.0 0.0 -1.0",
                                          "coeff-of-thrust": KT * 4 * math.pi**2 / (RHO * D**4), "coeff-of-torque": KM * KT * 8 * math.pi**3 / (RHO * D**5),
                                          "max-rpm": AIR["max_rotor_rad_s"] * 30 / math.pi, "propeller-diameter": D, "smoothing-tc": TAU}})
    order = [{"id": f"{NAMES[i]}_actuator"} for i in (0, 2, 3, 1)]
    kind = {"manual": {"id": "Manual_Controller", "type": "manual-controller-api", "manual-controller-api-settings": {"actuator-order": [{**o, "initial-value": 0.0} for o in order]}},
            "simple": {"id": "Simple_Flight_Controller", "airframe-setup": "quadrotor-x", "type": "simple-flight-api", "simple-flight-api-settings": {"actuator-order": order}}}
    robot = {"physics-type": "fast-physics", "links": links, "joints": joints, "controller": kind[controller], "actuators": rotors, "sensors": []}
    scene = {"id": "SceneBenchmark", "scene-type": "UnrealNative",
             "actors": [{"type": "robot", "name": "Drone1", "origin": {"xyz": "0 0 0", "rpy-deg": "0 0 0"}, "robot-config": "robot.jsonc"}],
             "clock": {"type": clock, "step-ns": round(DT * 1e9), **({"real-time-update-rate": step_ns, "pause-on-start": True} if clock == "steppable" else {})},
             "home-geo-point": {"latitude": 47.4, "longitude": 8.5, "altitude": 0.0}, "wind": {"velocity": f"{wind[0]} {wind[1]} 0.0"}}
    (Path(folder) / "robot.jsonc").write_text(json.dumps(robot, indent=1))
    (Path(folder) / "scene.jsonc").write_text(json.dumps(scene, indent=1))


class Runtime:
    """A projectairsim-runtime process, with a scene loaded and a client connected."""

    def __init__(self, controller, port=8989, **scene):
        from projectairsim import Drone, ProjectAirSimClient, World
        binary = Path(os.environ["AIRSIM_RUNTIME"]).resolve()
        self.log = open(f"/tmp/airsim-{port}.log", "w")
        self.process = subprocess.Popen([str(binary), "--topics-port", str(port), "--services-port", str(port + 1)], cwd=binary.parent, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(200):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port + 1)) == 0:
                    break
            time.sleep(0.1)
        self.folder = tempfile.TemporaryDirectory()
        configs(self.folder.name, controller, **scene)
        self.client = ProjectAirSimClient(address="127.0.0.1", port_topics=port, port_services=port + 1)
        self.client.connect()
        self.world = World(self.client, "scene.jsonc", delay_after_load_sec=0, sim_config_path=self.folder.name + "/")
        self.drone = Drone(self.client, self.world, "Drone1")

    def step(self, steps=1):
        s = self.world.step(round(steps * DT * 1e9))["robots"]["Drone1"]["state"]
        x, q, v, w = s["position"], s["orientation"], s["linear_velocity"], s["angular_velocity"]
        return State(*(np.array([a[k] for k in keys]) for a, keys in ((x, "xyz"), (v, "xyz"), (q, "wxyz"), (w, "xyz"))))

    def close(self):
        self.client.disconnect()
        self.process.terminate()
        self.process.wait(20)
        self.folder.cleanup()


class AirSim:
    name = "ProjectAirSim"

    def __init__(self, wind=None, port=None):
        self.sim, self.wind, self.k = Runtime("manual", port or 20000 + 2 * (os.getpid() % 5000)), wind, 0

    def signal(self, speeds):
        self.sim.drone.set_control_signals({f"{n}_actuator": float((s / AIR["max_rotor_rad_s"])**2) for n, s in zip(NAMES, speeds)})

    def step(self, speeds):
        if self.wind and self.k == round(self.wind[0] / DT):
            self.sim.world.set_wind_velocity(self.wind[1], 0.0, 0.0)
        self.signal(speeds)
        self.k += 1
        return self.sim.step()

    def close(self):
        self.sim.close()


def free_run(speeds, seconds):
    """(Simulated, wall) seconds with the clock that its documentation says runs as fast as the processor allows."""
    sim = Runtime("manual", clock="engine-driven")
    try:
        sim.drone.set_control_signals({f"{n}_actuator": float((s / AIR["max_rotor_rad_s"])**2) for n, s in zip(NAMES, speeds)})
        first, start = sim.world.get_sim_time(), time.perf_counter()
        time.sleep(seconds)
        return (sim.world.get_sim_time() - first) / 1e9, time.perf_counter() - start
    finally:
        sim.close()


async def survey(out, case, step_ns):
    """`step_ns`: wall time of a 4 ms step. Path following runs in a thread that falls behind a simulation stepped flat out, so
    the flight that is scored runs at real time and another one shows the speed."""
    sim = Runtime("simple", wind=(0.0, S["wind_toward_east_m_s"]), step_ns=step_ns)
    began, rows = time.perf_counter(), []

    async def until(task, seconds):
        for _ in range(round(seconds / 0.2)):
            state = sim.step(round(0.2 / DT))
            rows.append([round(float(x), 3) for x in (len(rows) * 0.2, *state.p)])
            await asyncio.sleep(0)
            if task.done():
                return task.result()
        raise TimeoutError("Project AirSim did not finish a command")
    try:
        sim.drone.enable_api_control()
        sim.drone.arm()
        await until(await sim.drone.takeoff_async(), 30)
        await until(await sim.drone.move_to_position_async(0.0, 0.0, -S["height_m"], S["speed_m_s"]), 60)
        await until(await sim.drone.move_on_path_async([[n, e, -S["height_m"]] for n, e in S["waypoints"]], S["speed_m_s"]), 240)
        outcome = "path flown"
    except TimeoutError as error:
        outcome = str(error)
    finally:
        wall = time.perf_counter() - began
        sim.close()
    save(out, "ProjectAirSim", case, ["t", "n", "e", "d"], rows, wall_s=wall, outcome=outcome)
    print(f"{case}: {outcome}, {rows[-1][0]:.0f} s of flight in {wall:.0f} s, ending at {rows[-1][1:]}", flush=True)


if __name__ == "__main__":
    out, what = sys.argv[1:]
    if what == "physics":
        fly_all(AirSim, out, workers=2)
    else:
        asyncio.run(survey(out, what, {"survey": round(DT * 1e9), "survey_fast": 1000}[what]))
