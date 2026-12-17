"""launch_testing: the three nodes fly the nominal survey over ROS topics and land."""

import os
import time
import unittest

import launch
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
import launch_testing
import launch_testing.actions
import pytest
import rclpy
from ament_index_python.packages import get_package_share_directory
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import String

SPEEDUP = 8


@pytest.mark.launch_test
def generate_test_description():
    path = os.path.join(get_package_share_directory("kestrel_ros"), "launch", "kestrel_sil.launch.py")
    # Exercise the installed launch file with the same integer string as speedup:=8.
    nodes = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(path), launch_arguments={"speedup": str(SPEEDUP)}.items()
    )
    return launch.LaunchDescription([nodes, launch_testing.actions.ReadyToTest()])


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
