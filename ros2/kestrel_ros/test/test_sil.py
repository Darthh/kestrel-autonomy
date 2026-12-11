"""launch_testing: the three nodes fly the nominal survey over ROS topics and land."""

import os
import time
import unittest

import launch
import launch_ros.actions
import launch_testing
import launch_testing.actions
import pytest
import rclpy
from ament_index_python.packages import get_package_share_directory
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import String

SPEEDUP = 8.0


@pytest.mark.launch_test
def generate_test_description():
    scenario = os.path.join(get_package_share_directory("kestrel_ros"), "scenarios", "nominal.cfg")
    nodes = [
        launch_ros.actions.Node(package="kestrel_ros", executable="sim_node", parameters=[{"speedup": SPEEDUP}]),
        launch_ros.actions.Node(package="kestrel_ros", executable="nav_node"),
        launch_ros.actions.Node(package="kestrel_ros", executable="mission_node", parameters=[{"scenario": scenario}]),
    ]
    return launch.LaunchDescription(nodes + [launch_testing.actions.ReadyToTest()])


class TestSoftwareInTheLoop(unittest.TestCase):
    def test_mission_completes_over_ros(self):
        rclpy.init()
        node = rclpy.create_node("kestrel_sil_test")
        outcome = []
        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        node.create_subscription(String, "/kestrel/outcome", lambda m: outcome.append(m.data), qos)
        deadline = time.time() + 360.0 / SPEEDUP + 60.0
        while not outcome and time.time() < deadline:
            rclpy.spin_once(node, timeout_sec=0.5)
        node.destroy_node()
        rclpy.shutdown()
        self.assertEqual(outcome[:1], ["completed"])
