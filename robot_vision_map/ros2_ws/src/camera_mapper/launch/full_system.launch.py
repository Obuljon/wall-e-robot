from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import FindExecutable, LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description() -> LaunchDescription:
    package_share = Path(get_package_share_directory("camera_mapper"))
    bridge_script = package_share / "bridge" / "main.py"

    left_topic = LaunchConfiguration("left_topic")
    right_topic = LaunchConfiguration("right_topic")
    map_topic = LaunchConfiguration("map_topic")
    map_frame_id = LaunchConfiguration("map_frame_id")
    baseline_m = LaunchConfiguration("baseline_m")
    start_bridge = LaunchConfiguration("start_bridge")
    bridge_host = LaunchConfiguration("bridge_host")
    bridge_port = LaunchConfiguration("bridge_port")
    bridge_allowed_origins = LaunchConfiguration("bridge_allowed_origins")

    return LaunchDescription(
        [
            DeclareLaunchArgument("left_topic", default_value="/camera/left/image_raw"),
            DeclareLaunchArgument("right_topic", default_value="/camera/right/image_raw"),
            DeclareLaunchArgument("map_topic", default_value="/map"),
            DeclareLaunchArgument("map_frame_id", default_value="base_link"),
            DeclareLaunchArgument("baseline_m", default_value="0.10"),
            DeclareLaunchArgument("horizontal_fov_degrees", default_value="72.0"),
            DeclareLaunchArgument("vertical_fov_degrees", default_value="49.0"),
            DeclareLaunchArgument("camera_height_m", default_value="0.30"),
            DeclareLaunchArgument("camera_pitch_degrees", default_value="10.0"),
            DeclareLaunchArgument("map_radius_m", default_value="6.0"),
            DeclareLaunchArgument("resolution_m", default_value="0.05"),
            DeclareLaunchArgument("min_depth_m", default_value="0.30"),
            DeclareLaunchArgument("max_depth_m", default_value="8.0"),
            DeclareLaunchArgument("min_disparity_px", default_value="1.0"),
            DeclareLaunchArgument("processing_width_px", default_value="640"),
            DeclareLaunchArgument("sample_step_px", default_value="4"),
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
                        "baseline_m": baseline_m,
                        "horizontal_fov_degrees": LaunchConfiguration("horizontal_fov_degrees"),
                        "vertical_fov_degrees": LaunchConfiguration("vertical_fov_degrees"),
                        "camera_height_m": LaunchConfiguration("camera_height_m"),
                        "camera_pitch_degrees": LaunchConfiguration("camera_pitch_degrees"),
                        "map_radius_m": LaunchConfiguration("map_radius_m"),
                        "resolution_m": LaunchConfiguration("resolution_m"),
                        "min_depth_m": LaunchConfiguration("min_depth_m"),
                        "max_depth_m": LaunchConfiguration("max_depth_m"),
                        "min_disparity_px": LaunchConfiguration("min_disparity_px"),
                        "processing_width_px": LaunchConfiguration("processing_width_px"),
                        "sample_step_px": LaunchConfiguration("sample_step_px"),
                    }
                ],
            ),
            ExecuteProcess(
                condition=IfCondition(start_bridge),
                cmd=[FindExecutable(name="python3"), str(bridge_script)],
                output="screen",
                additional_env={
                    "MAP_BRIDGE_HOST": bridge_host,
                    "MAP_BRIDGE_PORT": bridge_port,
                    "MAP_BRIDGE_ALLOWED_ORIGINS": bridge_allowed_origins,
                    "MAP_BRIDGE_TOPIC": map_topic,
                },
            ),
        ]
    )
