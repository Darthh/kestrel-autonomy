"""A scenario flight whose raw IMU, camera and lidar go out as ROS topics, for another navigation program."""

import os
from typing import List

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    share = get_package_share_directory("kestrel_ros")
    return LaunchDescription([
        DeclareLaunchArgument("scenario", default_value=os.path.join(share, "scenarios", "camera_flight.cfg")),
        DeclareLaunchArgument("seed", default_value="1"),
        DeclareLaunchArgument("speedup", default_value="1.0", description="simulation time per wall-clock second"),
        DeclareLaunchArgument("set", default_value="['']", description="scenario keys to change, such as \"['duration=60', 'lidar_motion_comp=1']\""),
        Node(package="kestrel_ros", executable="sensors_node", output="screen", parameters=[{
            "scenario": ParameterValue(LaunchConfiguration("scenario"), value_type=str),
            "seed": ParameterValue(LaunchConfiguration("seed"), value_type=int),
            "speedup": ParameterValue(LaunchConfiguration("speedup"), value_type=float),
            "set": ParameterValue(LaunchConfiguration("set"), value_type=List[str]),
        }]),
    ])
