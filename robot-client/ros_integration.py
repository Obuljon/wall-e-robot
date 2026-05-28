from __future__ import annotations

import logging
import math
import threading
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from config import Settings


LOGGER = logging.getLogger(__name__)
DEFAULT_LIDAR_PUBLISH_INTERVAL_SECONDS = 1.0

try:  # pragma: no cover - depends on ROS 2 environment
    import rclpy
    from rclpy.context import Context
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import LaserScan
except Exception as error:  # pragma: no cover - depends on ROS 2 environment
    rclpy = None
    Context = None
    SingleThreadedExecutor = None
    Node = object
    LaserScan = Any
    qos_profile_sensor_data = None
    ROS_IMPORT_ERROR: Exception | None = error
else:
    ROS_IMPORT_ERROR = None


@dataclass(slots=True)
class LidarReading:
    angle: float
    distance_m: float
    is_obstacle: bool


@dataclass(slots=True)
class LidarScanSnapshot:
    scan_topic: str
    frame_id: str | None
    timestamp: str
    min_distance_m: float
    max_distance_m: float
    range_min_m: float
    range_max_m: float
    reading_count: int
    obstacle_count: int
    obstacle_ratio: float
    nearest_obstacle_distance_m: float | None
    nearest_obstacle_angle: float | None
    readings: list[LidarReading]

    def to_payload(self) -> dict[str, Any]:
        return {
            "type": "lidar_scan",
            "scan_topic": self.scan_topic,
            "frame_id": self.frame_id,
            "timestamp": self.timestamp,
            "min_distance_m": self.min_distance_m,
            "max_distance_m": self.max_distance_m,
            "range_min_m": self.range_min_m,
            "range_max_m": self.range_max_m,
            "reading_count": self.reading_count,
            "obstacle_count": self.obstacle_count,
            "obstacle_ratio": self.obstacle_ratio,
            "nearest_obstacle_distance_m": self.nearest_obstacle_distance_m,
            "nearest_obstacle_angle": self.nearest_obstacle_angle,
            "readings": [asdict(reading) for reading in self.readings],
        }


class _LaserScanNode(Node):  # pragma: no cover - depends on ROS 2 environment
    def __init__(
        self,
        scan_topic: str,
        on_scan: Any,
        context: Context,
    ) -> None:
        super().__init__("wall_e_lidar_subscriber", context=context)
        self._subscription = self.create_subscription(
            LaserScan,
            scan_topic,
            on_scan,
            qos_profile_sensor_data,
        )


class RosLidarBridge:
    def __init__(self, settings: Settings) -> None:
        self.enabled = settings.ros_enabled
        self.scan_topic = settings.ros_scan_topic
        self.lidar_min_distance_m = max(settings.lidar_min_distance_m, 0.0)
        self.lidar_max_distance_m = max(
            settings.lidar_max_distance_m,
            self.lidar_min_distance_m,
        )
        self._latest_version = 0
        self._latest_snapshot: LidarScanSnapshot | None = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._missing_ros_logged = False

    @property
    def publish_interval_seconds(self) -> float:
        return DEFAULT_LIDAR_PUBLISH_INTERVAL_SECONDS

    @property
    def is_active(self) -> bool:
        return self.enabled and ROS_IMPORT_ERROR is None

    def start(self) -> None:
        if not self.enabled:
            LOGGER.info("ROS 2 integration is disabled")
            return

        if ROS_IMPORT_ERROR is not None:
            if not self._missing_ros_logged:
                LOGGER.warning(
                    "ROS 2 LiDAR bridge is enabled but ROS Python packages are unavailable: %s",
                    ROS_IMPORT_ERROR,
                )
                self._missing_ros_logged = True
            return

        if self._thread is not None and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._spin,
            name="ros-lidar-bridge",
            daemon=True,
        )
        self._thread.start()
        LOGGER.info("Started ROS 2 LiDAR bridge for topic %s", self.scan_topic)

    def stop(self) -> None:
        self._stop_event.set()

        if self._thread is None:
            return

        self._thread.join(timeout=5)
        if self._thread.is_alive():
            LOGGER.warning("Timed out while stopping ROS 2 LiDAR bridge")
        self._thread = None

    def latest_payload(self) -> tuple[int, dict[str, Any] | None]:
        with self._lock:
            if self._latest_snapshot is None:
                return self._latest_version, None
            return self._latest_version, self._latest_snapshot.to_payload()

    def _spin(self) -> None:  # pragma: no cover - depends on ROS 2 environment
        if rclpy is None or Context is None or SingleThreadedExecutor is None:
            return

        context = Context()
        executor: SingleThreadedExecutor | None = None
        node: _LaserScanNode | None = None

        try:
            rclpy.init(args=None, context=context)
            node = _LaserScanNode(
                scan_topic=self.scan_topic,
                on_scan=self._handle_scan,
                context=context,
            )
            executor = SingleThreadedExecutor(context=context)
            executor.add_node(node)

            while not self._stop_event.is_set() and rclpy.ok(context=context):
                executor.spin_once(timeout_sec=0.25)
        except Exception as error:
            LOGGER.warning("ROS 2 LiDAR bridge stopped: %s", error)
        finally:
            if executor is not None and node is not None:
                with suppress(Exception):
                    executor.remove_node(node)
            if executor is not None:
                with suppress(Exception):
                    executor.shutdown()
            if node is not None:
                with suppress(Exception):
                    node.destroy_node()
            with suppress(Exception):
                if rclpy.ok(context=context):
                    rclpy.shutdown(context=context)

    def _handle_scan(self, message: LaserScan) -> None:
        readings: list[LidarReading] = []
        obstacle_count = 0
        nearest_obstacle_distance_m: float | None = None
        nearest_obstacle_angle: float | None = None

        for index, raw_distance in enumerate(message.ranges):
            distance_m = float(raw_distance)
            if not math.isfinite(distance_m):
                continue
            if distance_m < float(message.range_min) or distance_m > float(message.range_max):
                continue

            angle = _normalize_angle_degrees(
                math.degrees(float(message.angle_min) + (index * float(message.angle_increment)))
            )
            is_obstacle = self.lidar_min_distance_m <= distance_m <= self.lidar_max_distance_m

            readings.append(
                LidarReading(
                    angle=round(angle, 2),
                    distance_m=round(distance_m, 3),
                    is_obstacle=is_obstacle,
                )
            )

            if not is_obstacle:
                continue

            obstacle_count += 1
            if (
                nearest_obstacle_distance_m is None
                or distance_m < nearest_obstacle_distance_m
            ):
                nearest_obstacle_distance_m = distance_m
                nearest_obstacle_angle = angle

        snapshot = LidarScanSnapshot(
            scan_topic=self.scan_topic,
            frame_id=_normalize_frame_id(getattr(message.header, "frame_id", None)),
            timestamp=_message_timestamp(message),
            min_distance_m=round(self.lidar_min_distance_m, 3),
            max_distance_m=round(self.lidar_max_distance_m, 3),
            range_min_m=round(float(message.range_min), 3),
            range_max_m=round(float(message.range_max), 3),
            reading_count=len(readings),
            obstacle_count=obstacle_count,
            obstacle_ratio=0.0 if not readings else round(obstacle_count / len(readings), 4),
            nearest_obstacle_distance_m=(
                None
                if nearest_obstacle_distance_m is None
                else round(nearest_obstacle_distance_m, 3)
            ),
            nearest_obstacle_angle=(
                None if nearest_obstacle_angle is None else round(nearest_obstacle_angle, 2)
            ),
            readings=readings,
        )

        with self._lock:
            self._latest_snapshot = snapshot
            self._latest_version += 1


def _normalize_angle_degrees(value: float) -> float:
    normalized = math.fmod(value + 180.0, 360.0)
    if normalized < 0:
        normalized += 360.0
    return normalized - 180.0


def _normalize_frame_id(value: Any) -> str | None:
    if value is None:
        return None

    normalized = str(value).strip()
    return normalized or None


def _message_timestamp(message: LaserScan) -> str:
    stamp = getattr(getattr(message, "header", None), "stamp", None)
    seconds = int(getattr(stamp, "sec", 0) or 0)
    nanoseconds = int(getattr(stamp, "nanosec", 0) or 0)
    if seconds > 0 or nanoseconds > 0:
        return datetime.fromtimestamp(
            seconds + (nanoseconds / 1_000_000_000),
            tz=timezone.utc,
        ).isoformat()
    return datetime.now(timezone.utc).isoformat()
