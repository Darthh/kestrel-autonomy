"""Gazebo Harmonic's MulticopterMotorModel and DART physics as a benchmark plant, with no autopilot and no rendering.

Runs in the px4io/px4-sitl-gazebo image, whose python3 has Gazebo's bindings.
"""
import os
import tempfile
import uuid
from pathlib import Path

import gz.math7  # noqa: F401  (or gz.sim8 cannot return a pose)
import numpy as np
from gz.msgs10.actuators_pb2 import Actuators
from gz.msgs10.wind_pb2 import Wind
from gz.sim8 import Link, Model, TestFixture, World, world_entity
from gz.transport13 import Node

from flights import AIR, DT, G, KD, KM, KT, ROTORS, SPIN, TAU, State, fly_all, matrix

# The x500's own links, which add up to the mission's airframe: base_link and four rotors 0.06 m above its origin.
BASE, ROTOR, UP = (2.0, 0.0216667, 0.04), (0.016076923, 3.846491e-07, 2.611585e-05, 2.649858e-05), 0.06
CENTRE = 4 * ROTOR[0] * UP / (BASE[0] + 4 * ROTOR[0])  # m, centre of mass above base_link's origin


def inertial(mass, x, y, z):
    return f"<inertial><mass>{mass}</mass><inertia><ixx>{x}</ixx><iyy>{y}</iyy><izz>{z}</izz></inertia></inertial>"


def sdf():
    rotors = ""
    for i, r in enumerate(ROTORS):
        rotors += f"""
    <link name="rotor_{i}"><pose>{r[0]} {-r[1]} {UP} 0 0 0</pose>{inertial(*ROTOR)}</link>
    <joint name="rotor_{i}_joint" type="revolute"><parent>base_link</parent><child>rotor_{i}</child>
      <axis><xyz>0 0 1</xyz><limit><lower>-1e16</lower><upper>1e16</upper></limit></axis></joint>
    <plugin filename="gz-sim-multicopter-motor-model-system" name="gz::sim::systems::MulticopterMotorModel">
      <jointName>rotor_{i}_joint</jointName><linkName>rotor_{i}</linkName><turningDirection>{'ccw' if SPIN[i] > 0 else 'cw'}</turningDirection>
      <timeConstantUp>{TAU}</timeConstantUp><timeConstantDown>{TAU}</timeConstantDown><maxRotVelocity>{AIR['max_rotor_rad_s']}</maxRotVelocity>
      <motorConstant>{KT}</motorConstant><momentConstant>{KM}</momentConstant><commandSubTopic>command/motor_speed</commandSubTopic>
      <motorNumber>{i}</motorNumber><rotorDragCoefficient>{KD}</rotorDragCoefficient><rollingMomentCoefficient>0</rollingMomentCoefficient>
      <rotorVelocitySlowdownSim>10</rotorVelocitySlowdownSim><motorType>velocity</motorType></plugin>"""
    return f"""<?xml version="1.0"?><sdf version="1.9"><world name="plant">
  <physics type="ode"><max_step_size>{DT}</max_step_size><real_time_factor>0</real_time_factor></physics><gravity>0 0 {-G}</gravity>
  <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
  <plugin filename="gz-sim-wind-effects-system" name="gz::sim::systems::WindEffects"><horizontal>
    <magnitude><time_for_rise>{DT}</time_for_rise></magnitude><direction><time_for_rise>{DT}</time_for_rise></direction></horizontal></plugin>
  <wind><linear_velocity>0 0 0</linear_velocity></wind>
  <model name="x500"><pose>0 0 0 0 0 1.5707963267948966</pose>
    <link name="base_link">{inertial(BASE[0], BASE[1], BASE[1], BASE[2])}</link>{rotors}
  </model></world></sdf>"""


def times(a, b):
    return np.array([a[0]*b[0] - a[1:] @ b[1:], *(a[0]*b[1:] + b[0]*a[1:] + np.cross(a[1:], b[1:]))])


TO_NED, TO_FRD = np.array([0.0, 0.5**0.5, 0.5**0.5, 0.0]), np.array([0.0, 1.0, 0.0, 0.0])


class Gazebo:
    name = "Gazebo"

    def __init__(self, wind=None):
        self.wind, self.k, self.state, self.link = wind, 0, None, None
        # Gazebo processes find each other. In one partition, drones flown side by side take each other's motor commands.
        os.environ["GZ_PARTITION"] = uuid.uuid4().hex
        file = tempfile.NamedTemporaryFile("w", suffix=".sdf", delete=False)
        file.write(sdf())
        file.close()
        self.fixture = TestFixture(file.name)
        self.fixture.on_pre_update(self.before)
        self.fixture.on_post_update(self.after)
        self.fixture.finalize()
        self.server = self.fixture.server()
        Path(file.name).unlink()
        self.node = Node()
        self.motors = self.node.advertise("/x500/command/motor_speed", Actuators)
        self.air = self.node.advertise("/world/plant/wind", Wind)
        self.watch = True

    def before(self, info, ecm):
        if self.link is None:
            self.link = Link(Model(World(world_entity(ecm)).model_by_name(ecm, "x500")).link_by_name(ecm, "base_link"))
            self.link.enable_velocity_checks(ecm, True)

    def after(self, info, ecm):
        if not self.watch:
            return
        pose, v, w = self.link.world_pose(ecm), self.link.world_linear_velocity(ecm), self.link.world_angular_velocity(ecm)
        if pose is None or v is None or w is None:
            return
        p, v, w = (np.array([a.y(), a.x(), -a.z()]) for a in (pose.pos(), v, w))
        q = pose.rot()
        q = times(times(TO_NED, np.array([q.w(), q.x(), q.y(), q.z()])), TO_FRD)
        R = matrix(q)
        up = -CENTRE * R[:, 2]
        self.state = State(p + up, v + np.cross(w, up), q, R.T @ w)

    def command(self, speeds):
        message = Actuators()
        message.velocity.extend(float(s) for s in speeds)
        self.motors.publish(message)

    def step(self, speeds):
        if self.wind and self.k == round(self.wind[0] / DT):
            message = Wind()
            message.linear_velocity.y = self.wind[1]
            message.enable_wind = True
            self.air.publish(message)
        self.command(speeds)
        self.server.run(True, 1, False)
        self.k += 1
        return self.state

    def coast(self, speeds, steps):
        """Steps with nothing read back, to time the simulator alone."""
        self.step(speeds)
        self.watch = False
        self.server.run(True, steps, False)

    def close(self):
        pass


if __name__ == "__main__":
    import sys
    fly_all(Gazebo, sys.argv[1])
