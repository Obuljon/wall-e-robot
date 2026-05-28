from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import FindExecutable, LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description() -> LaunchDescription:
    project_root = Path(__file__).resolve().parents[3]
    bridge_script = project_root / "bridge" / "main.py"

    left_topic = LaunchConfiguration("left_topic")
    right_topic = LaunchConfiguration("right_topic")
    map_topic = LaunchConfiguration("map_topic")
    map_frame_id = LaunchConfiguration("map_frame_id")
    start_bridge = LaunchConfiguration("start_bridge")

    return LaunchDescription(
        [
            DeclareLaunchArgument("left_topic", default_value="/camera/left/image_raw"),
            DeclareLaunchArgument("right_topic", default_value="/camera/right/image_raw"),
            DeclareLaunchArgument("map_topic", default_value="/map"),
            DeclareLaunchArgument("map_frame_id", default_value="base_link"),
            DeclareLaunchArgument("baseline_m", default_value="0.10"),
            DeclareLaunchArgument("start_bridge", default_value="true"),
            DeclareLaunchArgument("bridge_host", default_value="0.0.0.0"),
            DeclareLaunchArgument("bridge_port", default_value="8000"),
            DeclareLaunchArgument("bridge_allowed_origins", default_value="*"),
            Node(
                package="camera_mapper",
                executable="stereo_to_map",
                name="stereo_to_map",
                output="screen",
                parameters=[
                    {
                        "left_topic": left_topic,
                        "right_topic": right_topic,
                        "map_topic": map_topic,
                        "map_frame_id": map_frame_id,
                        "baseline_m": LaunchConfiguration("baseline_m"),
                    }
                ],
            ),
            ExecuteProcess(
                condition=IfCondition(start_bridge),
                cmd=[FindExecutable(name="python3"), str(bridge_script)],
                output="screen",
                additional_env={
                    "MAP_BRIDGE_HOST": LaunchConfiguration("bridge_host"),
                    "MAP_BRIDGE_PORT": LaunchConfiguration("bridge_port"),
                    "MAP_BRIDGE_ALLOWED_ORIGINS": LaunchConfiguration("bridge_allowed_origins"),
                    "MAP_BRIDGE_TOPIC": map_topic,
                },
            ),
        ]
    )
