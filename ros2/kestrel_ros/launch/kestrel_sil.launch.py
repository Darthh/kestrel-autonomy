"""Software-in-the-loop over ROS 2: simulated vehicle -> navigation filter -> mission -> vehicle."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    share = get_package_share_directory("kestrel_ros")
    return LaunchDescription([
        DeclareLaunchArgument("speedup", default_value="1.0", description="simulation time per wall-clock second"),
        DeclareLaunchArgument("scenario", default_value=os.path.join(share, "scenarios", "nominal.cfg")),
        DeclareLaunchArgument("filter", default_value="eskf"),
        Node(package="kestrel_ros", executable="sim_node", parameters=[{"speedup": ParameterValue(LaunchConfiguration("speedup"), value_type=float)}]),
        Node(package="kestrel_ros", executable="nav_node", parameters=[{"filter": LaunchConfiguration("filter")}]),
        Node(package="kestrel_ros", executable="mission_node", parameters=[{"scenario": LaunchConfiguration("scenario")}]),
    ])
