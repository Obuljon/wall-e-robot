from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description() -> LaunchDescription:
    package_share = Path(get_package_share_directory("drone_system"))
    config_path = package_share / "config" / "config.yaml"

    return LaunchDescription(
        [
            Node(
                package="drone_system",
                executable="bottle_detector_node",
                name="bottle_detector_node",
                output="screen",
                parameters=[str(config_path)],
            ),
            Node(
                package="drone_system",
                executable="map_builder_node",
                name="map_builder_node",
                output="screen",
                parameters=[str(config_path)],
            ),
            Node(
                package="drone_system",
                executable="mission_controller_node",
                name="mission_controller_node",
                output="screen",
                parameters=[str(config_path)],
            ),
        ]
    )
