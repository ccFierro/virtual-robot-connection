from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    config = Path(get_package_share_directory("virtual_robot_connection")) / "config/robot.yaml"
    return LaunchDescription([
        DeclareLaunchArgument("server_host", default_value="127.0.0.1"),
        DeclareLaunchArgument("server_port", default_value="8765"),
        DeclareLaunchArgument("participant_name", default_value="docente01"),
        DeclareLaunchArgument("robot_config_path", default_value=str(config)),
        Node(package="virtual_robot_connection", executable="connection", name="virtual_robot_connection",
             parameters=[{"server_host": LaunchConfiguration("server_host"),
                          "server_port": ParameterValue(LaunchConfiguration("server_port"), value_type=int),
                          "participant_name": LaunchConfiguration("participant_name"),
                          "robot_config_path": LaunchConfiguration("robot_config_path"),
                          "use_sim_time": True}]),
    ])
