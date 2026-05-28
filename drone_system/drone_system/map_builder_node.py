from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import rclpy
from geometry_msgs.msg import Pose
from nav_msgs.msg import MapMetaData, OccupancyGrid
from rclpy.node import Node
from sensor_msgs.msg import LaserScan, PointCloud2

try:
    from sensor_msgs_py import point_cloud2 as pc2
except ImportError:  # pragma: no cover - depends on ROS installation
    pc2 = None


class MapBuilderNode(Node):
    def __init__(self) -> None:
        super().__init__("map_builder_node")

        self.declare_parameter("sensor_source", "scan")
        self.declare_parameter("scan_topic", "/scan")
        self.declare_parameter("pointcloud_topic", "/pointcloud")
        self.declare_parameter("occupancy_topic", "/local_map/occupancy_grid")
        self.declare_parameter("map_frame_id", "base_link")
        self.declare_parameter("map_radius_m", 5.0)
        self.declare_parameter("resolution_m", 0.10)
        self.declare_parameter("laser_range_min_m", 0.10)
        self.declare_parameter("laser_range_max_m", 5.0)
        self.declare_parameter("pointcloud_obstacle_z_min_m", -0.30)
        self.declare_parameter("pointcloud_obstacle_z_max_m", 1.50)
        self.declare_parameter("pointcloud_stride", 4)
        self.declare_parameter("occupied_value", 100)
        self.declare_parameter("free_value", 0)
        self.declare_parameter("unknown_value", -1)

        self.sensor_source = str(self.get_parameter("sensor_source").value).strip().lower()
        self.scan_topic = str(self.get_parameter("scan_topic").value)
        self.pointcloud_topic = str(self.get_parameter("pointcloud_topic").value)
        self.occupancy_topic = str(self.get_parameter("occupancy_topic").value)
        self.map_frame_id = str(self.get_parameter("map_frame_id").value)
        self.map_radius_m = max(float(self.get_parameter("map_radius_m").value), 1.0)
        self.resolution_m = max(float(self.get_parameter("resolution_m").value), 0.02)
        self.laser_range_min_m = max(float(self.get_parameter("laser_range_min_m").value), 0.0)
        self.laser_range_max_m = max(float(self.get_parameter("laser_range_max_m").value), self.map_radius_m)
        self.pointcloud_obstacle_z_min_m = float(self.get_parameter("pointcloud_obstacle_z_min_m").value)
        self.pointcloud_obstacle_z_max_m = float(self.get_parameter("pointcloud_obstacle_z_max_m").value)
        self.pointcloud_stride = max(int(self.get_parameter("pointcloud_stride").value), 1)
        self.occupied_value = int(self.get_parameter("occupied_value").value)
        self.free_value = int(self.get_parameter("free_value").value)
        self.unknown_value = int(self.get_parameter("unknown_value").value)

        self.grid_cells = normalize_cell_count((self.map_radius_m * 2.0) / self.resolution_m)
        self.half_cells = self.grid_cells // 2
        self.origin_x = -self.half_cells * self.resolution_m
        self.origin_y = -self.half_cells * self.resolution_m
        self.max_extent_m = self.half_cells * self.resolution_m
        self.center_row = self.half_cells
        self.center_col = self.half_cells
        self._pointcloud_warning_emitted = False

        self._publisher = self.create_publisher(OccupancyGrid, self.occupancy_topic, 10)
        self._scan_subscription = None
        self._pointcloud_subscription = None

        if self.sensor_source in {"scan", "auto", "both"}:
            self._scan_subscription = self.create_subscription(
                LaserScan,
                self.scan_topic,
                self._on_scan,
                10,
            )
        if self.sensor_source in {"pointcloud", "auto", "both"}:
            self._pointcloud_subscription = self.create_subscription(
                PointCloud2,
                self.pointcloud_topic,
                self._on_pointcloud,
                10,
            )

        self.get_logger().info(
            f"Map builder node started sensor_source={self.sensor_source} occupancy_topic={self.occupancy_topic} "
            f"radius={self.map_radius_m:.2f}m resolution={self.resolution_m:.2f}m"
        )

    def _on_scan(self, message: LaserScan) -> None:
        grid = self._blank_grid()
        max_range = min(
            self.max_extent_m,
            self.laser_range_max_m,
            float(message.range_max) if math.isfinite(message.range_max) else self.laser_range_max_m,
        )
        min_range = max(
            self.laser_range_min_m,
            float(message.range_min) if math.isfinite(message.range_min) else 0.0,
        )

        for index, range_value in enumerate(message.ranges):
            angle = float(message.angle_min) + (index * float(message.angle_increment))
            if math.isnan(range_value):
                continue

            is_valid_hit = (
                math.isfinite(range_value)
                and min_range <= float(range_value) <= max_range
            )
            ray_distance = float(range_value) if is_valid_hit else max_range
            if ray_distance <= 0.0:
                continue

            target_x = math.cos(angle) * ray_distance
            target_y = math.sin(angle) * ray_distance
            cell = self._world_to_cell(target_x, target_y)
            if cell is None:
                continue

            self._raytrace(
                grid,
                end_row=cell[0],
                end_col=cell[1],
                mark_endpoint_occupied=is_valid_hit,
            )

        self._publish_grid(
            grid,
            stamp=message.header.stamp,
            frame_id=message.header.frame_id or self.map_frame_id,
        )

    def _on_pointcloud(self, message: PointCloud2) -> None:
        if pc2 is None:  # pragma: no cover - depends on ROS installation
            if not self._pointcloud_warning_emitted:
                self._pointcloud_warning_emitted = True
                self.get_logger().error(
                    "sensor_msgs_py.point_cloud2 is unavailable; pointcloud mapping is disabled."
                )
            return

        grid = self._blank_grid()
        occupied_cells: set[tuple[int, int]] = set()

        for index, point in enumerate(
            pc2.read_points(message, field_names=("x", "y", "z"), skip_nans=True)
        ):
            if index % self.pointcloud_stride != 0:
                continue

            x, y, z = float(point[0]), float(point[1]), float(point[2])
            if z < self.pointcloud_obstacle_z_min_m or z > self.pointcloud_obstacle_z_max_m:
                continue
            if math.hypot(x, y) > self.max_extent_m:
                continue

            cell = self._world_to_cell(x, y)
            if cell is not None:
                occupied_cells.add(cell)

        for row, col in occupied_cells:
            self._raytrace(
                grid,
                end_row=row,
                end_col=col,
                mark_endpoint_occupied=True,
            )

        self._publish_grid(
            grid,
            stamp=message.header.stamp,
            frame_id=message.header.frame_id or self.map_frame_id,
        )

    def _blank_grid(self) -> np.ndarray:
        return np.full(
            (self.grid_cells, self.grid_cells),
            self.unknown_value,
            dtype=np.int16,
        )

    def _world_to_cell(self, x_m: float, y_m: float) -> tuple[int, int] | None:
        if abs(x_m) > self.max_extent_m or abs(y_m) > self.max_extent_m:
            return None

        col = int(math.floor((x_m - self.origin_x) / self.resolution_m))
        row = int(math.floor((y_m - self.origin_y) / self.resolution_m))
        if row < 0 or col < 0 or row >= self.grid_cells or col >= self.grid_cells:
            return None
        return row, col

    def _raytrace(
        self,
        grid: np.ndarray,
        end_row: int,
        end_col: int,
        mark_endpoint_occupied: bool,
    ) -> None:
        line_cells = list(
            bresenham_cells(
                self.center_row,
                self.center_col,
                end_row,
                end_col,
            )
        )
        if not line_cells:
            return

        free_cells = line_cells[:-1] if mark_endpoint_occupied else line_cells
        for row, col in free_cells:
            if grid[row, col] != self.occupied_value:
                grid[row, col] = self.free_value

        if mark_endpoint_occupied:
            row, col = line_cells[-1]
            grid[row, col] = self.occupied_value

    def _publish_grid(self, grid: np.ndarray, stamp: Any, frame_id: str) -> None:
        message = OccupancyGrid()
        message.header.stamp = stamp if stamp is not None else self.get_clock().now().to_msg()
        message.header.frame_id = frame_id or self.map_frame_id
        message.info = MapMetaData()
        message.info.map_load_time = message.header.stamp
        message.info.resolution = float(self.resolution_m)
        message.info.width = self.grid_cells
        message.info.height = self.grid_cells
        message.info.origin = Pose()
        message.info.origin.position.x = float(self.origin_x)
        message.info.origin.position.y = float(self.origin_y)
        message.info.origin.position.z = 0.0
        message.info.origin.orientation.w = 1.0
        message.data = grid.astype(np.int16).reshape(-1).tolist()
        self._publisher.publish(message)
        self.get_logger().debug(
            f"Published occupancy grid size={self.grid_cells}x{self.grid_cells} frame_id={message.header.frame_id}"
        )


def normalize_cell_count(raw_count: float) -> int:
    count = max(int(math.ceil(raw_count)), 3)
    return count if count % 2 == 1 else count + 1


def bresenham_cells(
    start_row: int,
    start_col: int,
    end_row: int,
    end_col: int,
) -> Iterable[tuple[int, int]]:
    row = start_row
    col = start_col
    d_row = abs(end_row - start_row)
    d_col = abs(end_col - start_col)
    step_row = 1 if start_row < end_row else -1
    step_col = 1 if start_col < end_col else -1
    err = d_col - d_row

    while True:
        yield row, col
        if row == end_row and col == end_col:
            break
        doubled_error = err * 2
        if doubled_error > -d_row:
            err -= d_row
            col += step_col
        if doubled_error < d_col:
            err += d_col
            row += step_row


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = MapBuilderNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
