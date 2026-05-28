from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2  # type: ignore
import numpy as np
import rclpy
from ament_index_python.packages import PackageNotFoundError, get_package_share_directory
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import String

from .detector_backend import ObjectDetector


class BottleDetectorNode(Node):
    def __init__(self) -> None:
        super().__init__("bottle_detector_node")

        default_prototxt, default_weights = resolve_default_model_paths()
        self.declare_parameter("camera_topic", "/camera/image_raw")
        self.declare_parameter("detection_topic", "/detections/plastic_bottle")
        self.declare_parameter("detection_threshold", 0.55)
        self.declare_parameter("target_min_confidence", 0.55)
        self.declare_parameter("target_max_area_ratio", 0.45)
        self.declare_parameter("person_overlap_iou", 0.18)
        self.declare_parameter("inference_interval_ms", 0)
        self.declare_parameter("target_label", "bottle")
        self.declare_parameter("model_prototxt_path", str(default_prototxt))
        self.declare_parameter("model_weights_path", str(default_weights))

        camera_topic = self.get_parameter("camera_topic").value
        detection_topic = self.get_parameter("detection_topic").value
        detection_threshold = float(self.get_parameter("detection_threshold").value)
        target_min_confidence = float(self.get_parameter("target_min_confidence").value)
        target_max_area_ratio = float(self.get_parameter("target_max_area_ratio").value)
        person_overlap_iou = float(self.get_parameter("person_overlap_iou").value)
        inference_interval_ms = int(self.get_parameter("inference_interval_ms").value)
        target_label = str(self.get_parameter("target_label").value)
        model_prototxt_path = str(self.get_parameter("model_prototxt_path").value)
        model_weights_path = str(self.get_parameter("model_weights_path").value)

        self._publisher = self.create_publisher(String, detection_topic, 10)
        self._subscription = self.create_subscription(
            Image,
            camera_topic,
            self._on_image,
            10,
        )
        self._detector = ObjectDetector(
            enabled=True,
            prototxt_path=model_prototxt_path,
            weights_path=model_weights_path,
            target_label=target_label,
            confidence_threshold=detection_threshold,
            interval_ms=inference_interval_ms,
            target_min_confidence=target_min_confidence,
            target_max_area_ratio=target_max_area_ratio,
            person_overlap_iou=person_overlap_iou,
        )

        self.get_logger().info(
            f"Bottle detector node started camera_topic={camera_topic} "
            f"detection_topic={detection_topic} model={Path(model_weights_path).name}"
        )
        if not self._detector.enabled:
            self.get_logger().warning(
                "Detector backend is disabled; the node will publish negative detections until the model is fixed."
            )

    def _on_image(self, message: Image) -> None:
        try:
            frame = ros_image_to_bgr(message)
        except ValueError as error:
            self.get_logger().error(f"Unsupported image encoding: {error}")
            return

        detections = self._detector.detect(frame, stream_index=0)
        best_detection = select_best_detection(detections)
        timestamp = stamp_to_seconds(message.header.stamp, self.get_clock().now().nanoseconds / 1e9)

        payload = {
            "detected": best_detection is not None,
            "confidence": float(best_detection["confidence"]) if best_detection else 0.0,
            "bbox": bbox_to_list(best_detection["bbox"]) if best_detection else [0, 0, 0, 0],
            "timestamp": float(timestamp),
        }

        self._publisher.publish(String(data=json.dumps(payload, separators=(",", ":"))))
        if best_detection is not None:
            self.get_logger().debug(
                f"Published bottle detection confidence={payload['confidence']:.3f} "
                f"bbox={payload['bbox']}"
            )


def resolve_default_model_paths() -> tuple[Path, Path]:
    try:
        share_dir = Path(get_package_share_directory("drone_system"))
        prototxt = share_dir / "models" / "deploy.prototxt"
        weights = share_dir / "models" / "mobilenet_iter_73000.caffemodel"
        if prototxt.exists() and weights.exists():
            return prototxt, weights
    except PackageNotFoundError:
        pass

    repo_root = Path(__file__).resolve().parents[2]
    return (
        repo_root / "robot-client" / "models" / "deploy.prototxt",
        repo_root / "robot-client" / "models" / "mobilenet_iter_73000.caffemodel",
    )


def ros_image_to_bgr(message: Image) -> np.ndarray[Any, np.dtype[np.uint8]]:
    encoding = message.encoding.lower()
    data = np.frombuffer(message.data, dtype=np.uint8)

    if encoding in {"bgr8", "rgb8"}:
        frame = reshape_image(data, message.height, message.width, message.step, 3)
        if encoding == "rgb8":
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        return frame

    if encoding in {"bgra8", "rgba8"}:
        frame = reshape_image(data, message.height, message.width, message.step, 4)
        code = cv2.COLOR_RGBA2BGR if encoding == "rgba8" else cv2.COLOR_BGRA2BGR
        return cv2.cvtColor(frame, code)

    if encoding == "mono8":
        frame = reshape_image(data, message.height, message.width, message.step, 1)
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)

    raise ValueError(encoding)


def reshape_image(
    data: np.ndarray[Any, np.dtype[np.uint8]],
    height: int,
    width: int,
    step: int,
    channels: int,
) -> np.ndarray[Any, np.dtype[np.uint8]]:
    expected_row_width = width * channels
    if step < expected_row_width:
        raise ValueError(f"invalid step={step} for width={width} channels={channels}")

    frame = data.reshape((height, step))
    frame = frame[:, :expected_row_width]
    if channels == 1:
        return frame.reshape((height, width))
    return frame.reshape((height, width, channels))


def select_best_detection(detections: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not detections:
        return None
    return max(detections, key=lambda detection: float(detection.get("confidence", 0.0)))


def bbox_to_list(bbox: dict[str, Any]) -> list[int]:
    return [
        int(bbox.get("x", 0)),
        int(bbox.get("y", 0)),
        int(bbox.get("width", 0)),
        int(bbox.get("height", 0)),
    ]


def stamp_to_seconds(stamp: Any, fallback: float) -> float:
    sec = getattr(stamp, "sec", 0)
    nanosec = getattr(stamp, "nanosec", 0)
    if sec == 0 and nanosec == 0:
        return fallback
    return float(sec) + (float(nanosec) / 1_000_000_000.0)


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = BottleDetectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
