from __future__ import annotations

import json
import math
from dataclasses import dataclass
from enum import Enum
from typing import Any

import numpy as np
import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node
from std_msgs.msg import String


class MissionState(str, Enum):
    IDLE = "IDLE"
    SEARCHING = "SEARCHING"
    APPROACHING_BOTTLE = "APPROACHING_BOTTLE"
    AVOIDING_OBSTACLE = "AVOIDING_OBSTACLE"


@dataclass(slots=True)
class DetectionStatus:
    detected: bool
    confidence: float
    bbox: tuple[int, int, int, int]
    source_timestamp: float
    received_at: float


@dataclass(slots=True)
class MapSummary:
    front_clearance_m: float
    left_clearance_m: float
    right_clearance_m: float
    back_clearance_m: float
    left_pressure: float
    right_pressure: float
    map_radius_m: float
    occupied_cells: int
    received_at: float


class MissionControllerNode(Node):
    def __init__(self) -> None:
        super().__init__("mission_controller_node")

        self.declare_parameter("detection_topic", "/detections/plastic_bottle")
        self.declare_parameter("occupancy_topic", "/local_map/occupancy_grid")
        self.declare_parameter("cmd_vel_topic", "/drone/cmd_vel")
        self.declare_parameter("control_rate_hz", 10.0)
        self.declare_parameter("detection_timeout_s", 0.75)
        self.declare_parameter("map_timeout_s", 1.50)
        self.declare_parameter("image_width_px", 640)
        self.declare_parameter("image_height_px", 480)
        self.declare_parameter("search_yaw_speed_rad_s", 0.45)
        self.declare_parameter("search_forward_speed_m_s", 0.25)
        self.declare_parameter("search_patrol_clearance_m", 1.25)
        self.declare_parameter("approach_forward_speed_m_s", 0.65)
        self.declare_parameter("approach_yaw_gain", 0.90)
        self.declare_parameter("max_linear_speed_m_s", 1.00)
        self.declare_parameter("max_angular_speed_rad_s", 1.20)
        self.declare_parameter("obstacle_cost_threshold", 50)
        self.declare_parameter("obstacle_stop_distance_m", 1.00)
        self.declare_parameter("obstacle_avoid_distance_m", 1.80)
        self.declare_parameter("avoidance_linear_speed_m_s", 0.20)
        self.declare_parameter("avoid_turn_speed_rad_s", 0.85)
        self.declare_parameter("bottle_center_tolerance", 0.08)
        self.declare_parameter("bottle_stop_area_ratio", 0.20)

        detection_topic = str(self.get_parameter("detection_topic").value)
        occupancy_topic = str(self.get_parameter("occupancy_topic").value)
        cmd_vel_topic = str(self.get_parameter("cmd_vel_topic").value)
        control_rate_hz = max(float(self.get_parameter("control_rate_hz").value), 1.0)

        self.detection_timeout_s = max(float(self.get_parameter("detection_timeout_s").value), 0.1)
        self.map_timeout_s = max(float(self.get_parameter("map_timeout_s").value), 0.1)
        self.image_width_px = max(int(self.get_parameter("image_width_px").value), 1)
        self.image_height_px = max(int(self.get_parameter("image_height_px").value), 1)
        self.search_yaw_speed_rad_s = float(self.get_parameter("search_yaw_speed_rad_s").value)
        self.search_forward_speed_m_s = float(self.get_parameter("search_forward_speed_m_s").value)
        self.search_patrol_clearance_m = max(float(self.get_parameter("search_patrol_clearance_m").value), 0.2)
        self.approach_forward_speed_m_s = float(self.get_parameter("approach_forward_speed_m_s").value)
        self.approach_yaw_gain = float(self.get_parameter("approach_yaw_gain").value)
        self.max_linear_speed_m_s = max(float(self.get_parameter("max_linear_speed_m_s").value), 0.0)
        self.max_angular_speed_rad_s = max(float(self.get_parameter("max_angular_speed_rad_s").value), 0.0)
        self.obstacle_cost_threshold = int(self.get_parameter("obstacle_cost_threshold").value)
        self.obstacle_stop_distance_m = max(float(self.get_parameter("obstacle_stop_distance_m").value), 0.1)
        self.obstacle_avoid_distance_m = max(
            float(self.get_parameter("obstacle_avoid_distance_m").value),
            self.obstacle_stop_distance_m,
        )
        self.avoidance_linear_speed_m_s = float(self.get_parameter("avoidance_linear_speed_m_s").value)
        self.avoid_turn_speed_rad_s = float(self.get_parameter("avoid_turn_speed_rad_s").value)
        self.bottle_center_tolerance = max(float(self.get_parameter("bottle_center_tolerance").value), 0.0)
        self.bottle_stop_area_ratio = max(float(self.get_parameter("bottle_stop_area_ratio").value), 0.01)

        self._latest_detection: DetectionStatus | None = None
        self._latest_map_summary: MapSummary | None = None
        self._state = MissionState.IDLE

        self._cmd_publisher = self.create_publisher(Twist, cmd_vel_topic, 10)
        self._detection_subscription = self.create_subscription(
            String,
            detection_topic,
            self._on_detection,
            10,
        )
        self._map_subscription = self.create_subscription(
            OccupancyGrid,
            occupancy_topic,
            self._on_map,
            10,
        )
        self._timer = self.create_timer(1.0 / control_rate_hz, self._control_loop)

        self.get_logger().info(
            f"Mission controller started detection_topic={detection_topic} occupancy_topic={occupancy_topic} "
            f"cmd_vel_topic={cmd_vel_topic} control_rate_hz={control_rate_hz:.1f}"
        )

    def destroy_node(self) -> bool:
        self._cmd_publisher.publish(make_twist())
        return super().destroy_node()

    def _on_detection(self, message: String) -> None:
        try:
            payload = json.loads(message.data)
        except json.JSONDecodeError as error:
            self.get_logger().warning(f"Could not decode detection payload: {error}")
            return

        bbox = payload.get("bbox") or [0, 0, 0, 0]
        if not isinstance(bbox, list) or len(bbox) != 4:
            bbox = [0, 0, 0, 0]

        now_s = self._now_seconds()
        self._latest_detection = DetectionStatus(
            detected=bool(payload.get("detected", False)),
            confidence=float(payload.get("confidence", 0.0)),
            bbox=tuple(int(value) for value in bbox),
            source_timestamp=float(payload.get("timestamp", now_s)),
            received_at=now_s,
        )

    def _on_map(self, message: OccupancyGrid) -> None:
        summary = summarize_occupancy_grid(
            message,
            obstacle_cost_threshold=self.obstacle_cost_threshold,
            obstacle_avoid_distance_m=self.obstacle_avoid_distance_m,
            received_at=self._now_seconds(),
        )
        self._latest_map_summary = summary

    def _control_loop(self) -> None:
        now_s = self._now_seconds()
        detection_fresh = self._has_fresh_detection(now_s)
        map_fresh = self._has_fresh_map(now_s)
        map_summary = self._latest_map_summary if map_fresh else None
        obstacle_blocking = (
            map_summary is not None
            and map_summary.front_clearance_m <= self.obstacle_stop_distance_m
        )

        if not detection_fresh and map_summary is None:
            next_state = MissionState.IDLE
        elif obstacle_blocking:
            next_state = MissionState.AVOIDING_OBSTACLE
        elif detection_fresh:
            next_state = MissionState.APPROACHING_BOTTLE
        else:
            next_state = MissionState.SEARCHING

        self._transition_to(next_state)

        if next_state == MissionState.IDLE:
            command = make_twist()
        elif next_state == MissionState.SEARCHING:
            command = self._search_command(map_summary)
        elif next_state == MissionState.APPROACHING_BOTTLE:
            command = self._approach_command(self._latest_detection)
        else:
            command = self._avoidance_command(map_summary, self._latest_detection)

        self._cmd_publisher.publish(command)

    def _search_command(self, map_summary: MapSummary | None) -> Twist:
        if map_summary is None:
            return make_twist(
                angular_z=clamp(self.search_yaw_speed_rad_s, -self.max_angular_speed_rad_s, self.max_angular_speed_rad_s)
            )

        if map_summary.front_clearance_m > self.search_patrol_clearance_m:
            return make_twist(
                linear_x=clamp(self.search_forward_speed_m_s, 0.0, self.max_linear_speed_m_s),
                angular_z=clamp(self.search_yaw_speed_rad_s * 0.5, -self.max_angular_speed_rad_s, self.max_angular_speed_rad_s),
            )

        turn_sign = 1.0 if map_summary.left_clearance_m >= map_summary.right_clearance_m else -1.0
        return make_twist(
            angular_z=clamp(
                turn_sign * self.search_yaw_speed_rad_s,
                -self.max_angular_speed_rad_s,
                self.max_angular_speed_rad_s,
            )
        )

    def _approach_command(self, detection: DetectionStatus | None) -> Twist:
        if detection is None or not detection.detected:
            return self._search_command(self._latest_map_summary)

        x, y, width, height = detection.bbox
        bbox_center_x = x + (width / 2.0)
        center_error = ((bbox_center_x / self.image_width_px) - 0.5) * 2.0
        bbox_area_ratio = (width * height) / max(self.image_width_px * self.image_height_px, 1)
        yaw_command = clamp(
            -center_error * self.approach_yaw_gain,
            -self.max_angular_speed_rad_s,
            self.max_angular_speed_rad_s,
        )

        close_enough = (
            bbox_area_ratio >= self.bottle_stop_area_ratio
            and abs(center_error) <= self.bottle_center_tolerance
        )
        if close_enough:
            return make_twist(angular_z=yaw_command)

        proximity_scale = clamp(
            1.0 - min(bbox_area_ratio / self.bottle_stop_area_ratio, 1.0),
            0.15,
            1.0,
        )
        heading_scale = clamp(1.0 - min(abs(center_error), 1.0), 0.15, 1.0)
        linear_speed = clamp(
            self.approach_forward_speed_m_s * proximity_scale * heading_scale,
            0.0,
            self.max_linear_speed_m_s,
        )
        return make_twist(linear_x=linear_speed, angular_z=yaw_command)

    def _avoidance_command(
        self,
        map_summary: MapSummary | None,
        detection: DetectionStatus | None,
    ) -> Twist:
        if map_summary is None:
            return make_twist(
                angular_z=clamp(
                    self.avoid_turn_speed_rad_s,
                    -self.max_angular_speed_rad_s,
                    self.max_angular_speed_rad_s,
                )
            )

        turn_bias = map_summary.right_pressure - map_summary.left_pressure
        if abs(turn_bias) < 0.05:
            turn_bias = 1.0 if map_summary.left_clearance_m >= map_summary.right_clearance_m else -1.0

        angular_z = clamp(
            turn_bias * self.avoid_turn_speed_rad_s,
            -self.max_angular_speed_rad_s,
            self.max_angular_speed_rad_s,
        )

        if detection is not None and detection.detected:
            bottle_heading = self._approach_command(detection).angular.z
            angular_z = clamp(
                angular_z + (bottle_heading * 0.25),
                -self.max_angular_speed_rad_s,
                self.max_angular_speed_rad_s,
            )

        linear_x = 0.0
        if map_summary.front_clearance_m > (self.obstacle_stop_distance_m * 0.5):
            linear_x = clamp(
                self.avoidance_linear_speed_m_s,
                0.0,
                self.max_linear_speed_m_s,
            )

        return make_twist(linear_x=linear_x, angular_z=angular_z)

    def _has_fresh_detection(self, now_s: float) -> bool:
        if self._latest_detection is None:
            return False
        if not self._latest_detection.detected:
            return False
        return (now_s - self._latest_detection.received_at) <= self.detection_timeout_s

    def _has_fresh_map(self, now_s: float) -> bool:
        if self._latest_map_summary is None:
            return False
        return (now_s - self._latest_map_summary.received_at) <= self.map_timeout_s

    def _transition_to(self, next_state: MissionState) -> None:
        if next_state == self._state:
            return
        self.get_logger().info(f"Mission state transition {self._state.value} -> {next_state.value}")
        self._state = next_state

    def _now_seconds(self) -> float:
        return self.get_clock().now().nanoseconds / 1_000_000_000.0


def summarize_occupancy_grid(
    message: OccupancyGrid,
    obstacle_cost_threshold: int,
    obstacle_avoid_distance_m: float,
    received_at: float,
) -> MapSummary:
    width = int(message.info.width)
    height = int(message.info.height)
    resolution = float(message.info.resolution)
    origin_x = float(message.info.origin.position.x)
    origin_y = float(message.info.origin.position.y)
    map_radius_m = max(width, height) * resolution / 2.0

    clearance = {
        "front": map_radius_m,
        "left": map_radius_m,
        "right": map_radius_m,
        "back": map_radius_m,
    }
    left_pressure = 0.0
    right_pressure = 0.0
    occupied_cells = 0

    grid = np.array(message.data, dtype=np.int16).reshape((height, width))
    for row in range(height):
        y_m = origin_y + ((row + 0.5) * resolution)
        for col in range(width):
            cost = int(grid[row, col])
            if cost < obstacle_cost_threshold:
                continue

            x_m = origin_x + ((col + 0.5) * resolution)
            distance_m = math.hypot(x_m, y_m)
            if distance_m <= resolution:
                continue

            occupied_cells += 1
            sector = resolve_sector(x_m, y_m)
            clearance[sector] = min(clearance[sector], distance_m)

            if x_m > 0.0 and distance_m <= obstacle_avoid_distance_m:
                weight = max(
                    (obstacle_avoid_distance_m - distance_m + resolution) / max(obstacle_avoid_distance_m, resolution),
                    0.0,
                )
                if y_m >= 0.0:
                    left_pressure += weight
                else:
                    right_pressure += weight

    return MapSummary(
        front_clearance_m=clearance["front"],
        left_clearance_m=clearance["left"],
        right_clearance_m=clearance["right"],
        back_clearance_m=clearance["back"],
        left_pressure=left_pressure,
        right_pressure=right_pressure,
        map_radius_m=map_radius_m,
        occupied_cells=occupied_cells,
        received_at=received_at,
    )


def resolve_sector(x_m: float, y_m: float) -> str:
    if x_m >= abs(y_m):
        return "front"
    if -x_m >= abs(y_m):
        return "back"
    if y_m >= abs(x_m):
        return "left"
    return "right"


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(value, maximum))


def make_twist(linear_x: float = 0.0, angular_z: float = 0.0) -> Twist:
    command = Twist()
    command.linear.x = float(linear_x)
    command.angular.z = float(angular_z)
    return command


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = MissionControllerNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
