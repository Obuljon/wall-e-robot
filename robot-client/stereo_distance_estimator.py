from __future__ import annotations

import logging
import math
import time
from typing import Any


LOGGER = logging.getLogger(__name__)


class StereoDistanceEstimator:
    def __init__(
        self,
        enabled: bool,
        left_camera_slot: int,
        right_camera_slot: int,
        baseline_cm: float,
        horizontal_fov_degrees: float,
        min_disparity_px: float,
        log_interval_ms: int,
    ) -> None:
        self.enabled = enabled
        self.left_camera_slot = left_camera_slot
        self.right_camera_slot = right_camera_slot
        self.baseline_cm = baseline_cm
        self.horizontal_fov_degrees = horizontal_fov_degrees
        self.min_disparity_px = min_disparity_px
        self.log_interval_ms = max(log_interval_ms, 0)
        self._last_logged_at_ms = 0.0

        LOGGER.info(
            "Stereo distance estimator enabled=%s left=%s right=%s baseline_cm=%.1f fov_deg=%.1f",
            self.enabled,
            self.left_camera_slot,
            self.right_camera_slot,
            self.baseline_cm,
            self.horizontal_fov_degrees,
        )

    def log_estimate(self, snapshots: list[dict[str, Any]]) -> None:
        estimate = self.annotate_distances(snapshots)
        if estimate is None:
            return

        now_ms = time.monotonic() * 1000
        if (
            self.log_interval_ms > 0
            and now_ms - self._last_logged_at_ms < self.log_interval_ms
        ):
            return

        self._last_logged_at_ms = now_ms
        LOGGER.info(
            "Special object detected distance_estimate_cm=%.1f disparity_px=%.1f left_slot=%s right_slot=%s",
            estimate["distance_cm"],
            estimate["disparity_px"],
            self.left_camera_slot,
            self.right_camera_slot,
        )

    def annotate_distances(
        self,
        snapshots: list[dict[str, Any]],
    ) -> dict[str, float] | None:
        if not self.enabled:
            return None

        left_snapshot = find_snapshot_for_slot(snapshots, self.left_camera_slot)
        right_snapshot = find_snapshot_for_slot(snapshots, self.right_camera_slot)
        if left_snapshot is None or right_snapshot is None:
            return None

        left_detection = pick_primary_detection(left_snapshot.get("objects"))
        right_detection = pick_primary_detection(right_snapshot.get("objects"))
        if left_detection is None or right_detection is None:
            return None

        frame_width = int(left_snapshot.get("width", 0))
        if frame_width <= 0:
            return None

        left_center_x = bbox_center_x(left_detection["bbox"])
        right_center_x = bbox_center_x(right_detection["bbox"])
        disparity_px = abs(left_center_x - right_center_x)
        if disparity_px < self.min_disparity_px:
            return None

        focal_length_px = frame_width / (
            2 * math.tan(math.radians(self.horizontal_fov_degrees) / 2)
        )
        distance_cm = (self.baseline_cm * focal_length_px) / disparity_px
        if not math.isfinite(distance_cm):
            return None

        rounded_distance_cm = round(distance_cm, 1)
        rounded_distance_m = round(distance_cm / 100.0, 2)
        left_detection["distance_cm"] = rounded_distance_cm
        left_detection["distance_m"] = rounded_distance_m
        right_detection["distance_cm"] = rounded_distance_cm
        right_detection["distance_m"] = rounded_distance_m

        return {
            "distance_cm": rounded_distance_cm,
            "disparity_px": round(disparity_px, 1),
        }


def find_snapshot_for_slot(
    snapshots: list[dict[str, Any]],
    cam_index: int,
) -> dict[str, Any] | None:
    for snapshot in snapshots:
        if snapshot.get("cam_index") == cam_index:
            return snapshot
    return None


def pick_primary_detection(objects: Any) -> dict[str, Any] | None:
    if not isinstance(objects, list) or not objects:
        return None

    sorted_objects = sorted(
        (
            object_info
            for object_info in objects
            if isinstance(object_info, dict) and object_info.get("bbox")
        ),
        key=lambda object_info: float(object_info.get("confidence", 0.0)),
        reverse=True,
    )
    return sorted_objects[0] if sorted_objects else None


def bbox_center_x(bbox: dict[str, Any]) -> float:
    x = float(bbox.get("x", 0))
    width = float(bbox.get("width", 0))
    return x + (width / 2)
