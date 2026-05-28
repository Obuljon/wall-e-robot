from __future__ import annotations

try:
    import cv2
except ImportError:  # pragma: no cover - depends on system packages
    cv2 = None

from cv_bridge import CvBridge
from message_filters import ApproximateTimeSynchronizer, Subscriber
from nav_msgs.msg import OccupancyGrid
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from .map_publisher import OccupancyGridBuilder, StereoMapConfig, StereoOccupancyProjector


class StereoToMapNode(Node):
    def __init__(self) -> None:
        super().__init__("stereo_to_map")

        self.declare_parameter("left_topic", "/camera/left/image_raw")
        self.declare_parameter("right_topic", "/camera/right/image_raw")
        self.declare_parameter("map_topic", "/map")
        self.declare_parameter("map_frame_id", "base_link")
        self.declare_parameter("approximate_sync_slop", 0.08)
        self.declare_parameter("baseline_m", 0.10)
        self.declare_parameter("horizontal_fov_degrees", 72.0)
        self.declare_parameter("vertical_fov_degrees", 49.0)
        self.declare_parameter("camera_height_m", 0.30)
        self.declare_parameter("camera_pitch_degrees", 10.0)
        self.declare_parameter("map_radius_m", 6.0)
        self.declare_parameter("resolution_m", 0.05)
        self.declare_parameter("min_depth_m", 0.30)
        self.declare_parameter("max_depth_m", 8.0)
        self.declare_parameter("min_disparity_px", 1.0)
        self.declare_parameter("ground_tolerance_m", 0.08)
        self.declare_parameter("obstacle_height_threshold_m", 0.10)
        self.declare_parameter("hole_depth_threshold_m", 0.12)
        self.declare_parameter("processing_width_px", 640)
        self.declare_parameter("sample_step_px", 4)
        self.declare_parameter("occupied_vote_threshold", 2)
        self.declare_parameter("free_vote_threshold", 1)
        self.declare_parameter("stereo_min_disparity", 0)
        self.declare_parameter("stereo_num_disparities", 128)
        self.declare_parameter("stereo_block_size", 5)
        self.declare_parameter("stereo_uniqueness_ratio", 8)
        self.declare_parameter("stereo_speckle_window_size", 50)
        self.declare_parameter("stereo_speckle_range", 2)
        self.declare_parameter("stereo_disp12_max_diff", 1)

        if cv2 is None:
            raise RuntimeError(
                "OpenCV is required for stereo_to_map. Install python3-opencv before running."
            )

        self.bridge = CvBridge()
        self.map_topic = str(self.get_parameter("map_topic").value)
        self.map_frame_id = str(self.get_parameter("map_frame_id").value)

        self.projector = StereoOccupancyProjector(
            StereoMapConfig(
                baseline_m=max(float(self.get_parameter("baseline_m").value), 0.01),
                horizontal_fov_degrees=max(
                    float(self.get_parameter("horizontal_fov_degrees").value),
                    1.0,
                ),
                vertical_fov_degrees=max(
                    float(self.get_parameter("vertical_fov_degrees").value),
                    1.0,
                ),
                camera_height_m=max(float(self.get_parameter("camera_height_m").value), 0.01),
                camera_pitch_degrees=float(self.get_parameter("camera_pitch_degrees").value),
                map_radius_m=max(float(self.get_parameter("map_radius_m").value), 1.0),
                resolution_m=max(float(self.get_parameter("resolution_m").value), 0.02),
                min_depth_m=max(float(self.get_parameter("min_depth_m").value), 0.05),
                max_depth_m=max(float(self.get_parameter("max_depth_m").value), 0.5),
                min_disparity_px=max(float(self.get_parameter("min_disparity_px").value), 0.1),
                ground_tolerance_m=max(
                    float(self.get_parameter("ground_tolerance_m").value),
                    0.01,
                ),
                obstacle_height_threshold_m=max(
                    float(self.get_parameter("obstacle_height_threshold_m").value),
                    0.01,
                ),
                hole_depth_threshold_m=max(
                    float(self.get_parameter("hole_depth_threshold_m").value),
                    0.01,
                ),
                processing_width_px=max(int(self.get_parameter("processing_width_px").value), 96),
                sample_step_px=max(int(self.get_parameter("sample_step_px").value), 1),
                occupied_vote_threshold=max(
                    int(self.get_parameter("occupied_vote_threshold").value),
                    1,
                ),
                free_vote_threshold=max(
                    int(self.get_parameter("free_vote_threshold").value),
                    1,
                ),
                stereo_min_disparity=int(self.get_parameter("stereo_min_disparity").value),
                stereo_num_disparities=max(
                    int(self.get_parameter("stereo_num_disparities").value),
                    16,
                ),
                stereo_block_size=max(int(self.get_parameter("stereo_block_size").value), 3),
                stereo_uniqueness_ratio=max(
                    int(self.get_parameter("stereo_uniqueness_ratio").value),
                    0,
                ),
                stereo_speckle_window_size=max(
                    int(self.get_parameter("stereo_speckle_window_size").value),
                    0,
                ),
                stereo_speckle_range=max(
                    int(self.get_parameter("stereo_speckle_range").value),
                    0,
                ),
                stereo_disp12_max_diff=int(self.get_parameter("stereo_disp12_max_diff").value),
            )
        )
        self.grid_builder = OccupancyGridBuilder(self.projector)
        self.map_publisher = self.create_publisher(OccupancyGrid, self.map_topic, 10)

        left_topic = str(self.get_parameter("left_topic").value)
        right_topic = str(self.get_parameter("right_topic").value)
        sync_slop = max(float(self.get_parameter("approximate_sync_slop").value), 0.0)

        self.left_subscriber = Subscriber(
            self,
            Image,
            left_topic,
            qos_profile=qos_profile_sensor_data,
        )
        self.right_subscriber = Subscriber(
            self,
            Image,
            right_topic,
            qos_profile=qos_profile_sensor_data,
        )
        self.synchronizer = ApproximateTimeSynchronizer(
            [self.left_subscriber, self.right_subscriber],
            queue_size=8,
            slop=sync_slop,
        )
        self.synchronizer.registerCallback(self._on_stereo_pair)

        self._frames_processed = 0
        self.get_logger().info(
            "Stereo mapper ready left=%s right=%s map=%s frame=%s radius=%.2fm resolution=%.2fm",
            left_topic,
            right_topic,
            self.map_topic,
            self.map_frame_id,
            self.projector.config.map_radius_m,
            self.projector.config.resolution_m,
        )

    def _on_stereo_pair(self, left_message: Image, right_message: Image) -> None:
        try:
            left_gray = self.bridge.imgmsg_to_cv2(left_message, desired_encoding="mono8")
            right_gray = self.bridge.imgmsg_to_cv2(right_message, desired_encoding="mono8")
        except Exception as error:  # pragma: no cover - hardware/runtime dependent
            self.get_logger().warning(f"Failed to convert stereo images via cv_bridge: {error}")
            return

        left_array = np.asarray(left_gray)
        right_array = np.asarray(right_gray)
        if left_array.ndim != 2 or right_array.ndim != 2:
            self.get_logger().warning("Stereo mapper expects mono images after conversion")
            return

        if left_array.shape[0] < 48 or left_array.shape[1] < 64:
            self.get_logger().warning("Left camera frame is too small for stereo mapping")
            return
        if right_array.shape != left_array.shape:
            min_height = min(left_array.shape[0], right_array.shape[0])
            min_width = min(left_array.shape[1], right_array.shape[1])
            left_array = left_array[:min_height, :min_width]
            right_array = right_array[:min_height, :min_width]

        grid = self.projector.project(cv2, left_array, right_array)
        frame_id = left_message.header.frame_id or self.map_frame_id
        map_message = self.grid_builder.build_message(
            grid=grid,
            stamp=left_message.header.stamp,
            frame_id=frame_id,
        )
        self.map_publisher.publish(map_message)

        self._frames_processed += 1
        if self._frames_processed % 30 == 0:
            occupied_ratio = float(np.count_nonzero(grid == 100)) / max(grid.size, 1)
            self.get_logger().info(
                "Published /map from stereo pair #%s occupancy_ratio=%.3f",
                self._frames_processed,
                occupied_ratio,
            )


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = StereoToMapNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
