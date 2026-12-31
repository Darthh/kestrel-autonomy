"""launch_testing: one short flight with camera and lidar, whose raw samples arrive whole, in order and in step."""

import os
import struct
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
from nav_msgs.msg import Odometry
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import CameraInfo, Image, Imu, PointCloud2
from std_msgs.msg import String
from tf2_msgs.msg import TFMessage

SECONDS = 15


@pytest.mark.launch_test
def generate_test_description():
    path = os.path.join(get_package_share_directory("kestrel_ros"), "launch", "kestrel_sensors.launch.py")
    changes = f"['duration={SECONDS}', 'lidar_odometry=1', 'lidar_motion_comp=1']"
    node = IncludeLaunchDescription(PythonLaunchDescriptionSource(path), launch_arguments={"set": changes}.items())
    # The flight starts when the test listens, or its first samples would be lost.
    return launch.LaunchDescription([launch.actions.TimerAction(period=4.0, actions=[node]), launch_testing.actions.ReadyToTest()])


def seconds(message):
    return message.header.stamp.sec + 1e-9 * message.header.stamp.nanosec


class TestSensors(unittest.TestCase):
    def test_raw_samples_arrive(self):
        rclpy.init()
        node = rclpy.create_node("kestrel_sensors_test")
        got = {}
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        for kind, topic, qos in (
            (Imu, "/kestrel/imu", 1000), (Image, "/kestrel/camera/image_raw", 50), (CameraInfo, "/kestrel/camera/camera_info", 50),
            (PointCloud2, "/kestrel/lidar/points", 50), (Odometry, "/kestrel/truth", 100), (Odometry, "/kestrel/odometry", 100),
            (String, "/kestrel/outcome", latched), (TFMessage, "/tf_static", latched),
        ):
            got[topic] = []
            node.create_subscription(kind, topic, got[topic].append, qos)
        deadline = time.time() + 90.0
        while not got["/kestrel/outcome"] and time.time() < deadline:
            rclpy.spin_once(node, timeout_sec=0.5)
        for _ in range(200):  # what was still on its way
            rclpy.spin_once(node, timeout_sec=0.01)
        node.destroy_node()
        rclpy.shutdown()

        self.assertEqual([m.data for m in got["/kestrel/outcome"]], ["timeout"])  # cut short by `duration`
        for topic, rate in (("/kestrel/imu", 200), ("/kestrel/camera/image_raw", 10), ("/kestrel/camera/camera_info", 10),
                            ("/kestrel/lidar/points", 5), ("/kestrel/truth", 20), ("/kestrel/odometry", 20)):
            times = [seconds(m) for m in got[topic]]
            self.assertGreater(len(times), 0.95 * rate * SECONDS, topic)
            self.assertTrue(all(b > a for a, b in zip(times, times[1:])), topic)

        image, info = got["/kestrel/camera/image_raw"][-1], got["/kestrel/camera/camera_info"][-1]
        self.assertEqual((image.width, image.height, image.encoding, len(image.data)), (320, 240, "mono8", 320 * 240))
        self.assertEqual(image.header, info.header)
        self.assertGreater(max(image.data) - min(image.data), 60)  # a picture of something
        self.assertEqual((info.k[0], info.distortion_model, len(info.d)), (160.0, "plumb_bob", 5))

        cloud = got["/kestrel/lidar/points"][-1]
        self.assertEqual([f.name for f in cloud.fields], ["x", "y", "z", "time", "ring"])
        self.assertGreater(cloud.width, 100)
        at = {f.name: f.offset for f in cloud.fields}
        after = [struct.unpack_from("<f", cloud.data, i * cloud.point_step + at["time"])[0] for i in range(cloud.width)]
        self.assertEqual(after[0], 0.0)  # the stamp is that of the first echo
        self.assertEqual(after, sorted(after))
        self.assertTrue(0.1 < after[-1] < 0.2001)

        frames = {t.child_frame_id for m in got["/tf_static"] for t in m.transforms}
        self.assertEqual(frames, {"camera_optical", "lidar_frd"})
