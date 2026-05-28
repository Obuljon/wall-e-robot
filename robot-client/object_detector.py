from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

try:
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - optional until dependencies are installed
    cv2 = None


LOGGER = logging.getLogger(__name__)
PERSON_LABEL = "person"
VOC_LABELS = (
    "background",
    "aeroplane",
    "bicycle",
    "bird",
    "boat",
    "bottle",
    "bus",
    "car",
    "cat",
    "chair",
    "cow",
    "diningtable",
    "dog",
    "horse",
    "motorbike",
    "person",
    "pottedplant",
    "sheep",
    "sofa",
    "train",
    "tvmonitor",
)


class ObjectDetector:
    def __init__(
        self,
        enabled: bool,
        prototxt_path: str,
        weights_path: str,
        target_label: str,
        confidence_threshold: float,
        interval_ms: int,
        target_min_confidence: float,
        target_max_area_ratio: float,
        person_overlap_iou: float,
    ) -> None:
        self.enabled = enabled and cv2 is not None
        self.target_label = target_label.strip().lower()
        self.confidence_threshold = min(max(confidence_threshold, 0.0), 1.0)
        self.interval_ms = max(interval_ms, 0)
        self.target_min_confidence = min(max(target_min_confidence, 0.0), 1.0)
        self.target_max_area_ratio = max(target_max_area_ratio, 0.01)
        self.person_overlap_iou = min(max(person_overlap_iou, 0.0), 1.0)
        self._net: Any | None = None
        self._last_detection_at_ms: dict[int, float] = {}
        self._cached_detections: dict[int, list[dict[str, Any]]] = {}

        if not self.enabled:
            LOGGER.info("Object detection disabled")
            return

        prototxt = Path(prototxt_path)
        weights = Path(weights_path)
        if not prototxt.is_file() or not weights.is_file():
            LOGGER.warning(
                "Object detection disabled because model files are missing: %s %s",
                prototxt,
                weights,
            )
            self.enabled = False
            return

        try:
            self._net = cv2.dnn.readNetFromCaffe(str(prototxt), str(weights))
        except Exception as error:  # pragma: no cover - depends on local OpenCV build
            LOGGER.warning("Could not load object detection model: %s", error)
            self.enabled = False
            self._net = None
            return

        LOGGER.info(
            "Object detection enabled for label=%s threshold=%.2f target_min_confidence=%.2f interval_ms=%s",
            self.target_label,
            self.confidence_threshold,
            self.target_min_confidence,
            self.interval_ms,
        )

    def detect(self, frame: Any, cam_index: int) -> list[dict[str, Any]]:
        if not self.enabled or self._net is None or cv2 is None:
            return []

        now_ms = time.monotonic() * 1000
        last_detection_at_ms = self._last_detection_at_ms.get(cam_index)
        if (
            last_detection_at_ms is not None
            and self.interval_ms > 0
            and now_ms - last_detection_at_ms < self.interval_ms
        ):
            return clone_detections(self._cached_detections.get(cam_index, []))

        blob = cv2.dnn.blobFromImage(
            cv2.resize(frame, (300, 300)),
            0.007843,
            (300, 300),
            127.5,
        )
        self._net.setInput(blob)
        raw_detections = self._net.forward()
        candidates = self._parse_candidates(
            raw_detections,
            frame.shape[1],
            frame.shape[0],
        )
        detections = self._filter_target_detections(
            candidates,
            frame.shape[1],
            frame.shape[0],
        )
        self._last_detection_at_ms[cam_index] = now_ms
        self._cached_detections[cam_index] = detections
        return clone_detections(detections)

    def annotate(self, frame: Any, detections: list[dict[str, Any]]) -> Any:
        if cv2 is None or not detections:
            return frame

        for detection in detections:
            bbox = detection.get("bbox")
            if not bbox:
                continue

            start_point = (int(bbox["x"]), int(bbox["y"]))
            end_point = (
                int(bbox["x"] + bbox["width"]),
                int(bbox["y"] + bbox["height"]),
            )
            cv2.rectangle(frame, start_point, end_point, (40, 212, 152), 2)
            label = (
                f"{detection['label']} {detection['confidence'] * 100:.0f}%"
            )
            text_origin = (
                start_point[0],
                max(start_point[1] - 8, 20),
            )
            cv2.putText(
                frame,
                label,
                text_origin,
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (40, 212, 152),
                2,
                cv2.LINE_AA,
            )

        return frame

    def _parse_candidates(
        self,
        raw_detections: Any,
        frame_width: int,
        frame_height: int,
    ) -> list[dict[str, Any]]:
        detections: list[dict[str, Any]] = []

        for index in range(raw_detections.shape[2]):
            confidence = float(raw_detections[0, 0, index, 2])
            if confidence < self.confidence_threshold:
                continue

            class_id = int(raw_detections[0, 0, index, 1])
            if class_id < 0 or class_id >= len(VOC_LABELS):
                continue

            label = VOC_LABELS[class_id]
            if label not in {self.target_label, PERSON_LABEL}:
                continue

            box = raw_detections[0, 0, index, 3:7] * [
                frame_width,
                frame_height,
                frame_width,
                frame_height,
            ]
            x1, y1, x2, y2 = box.astype("int")
            x1 = max(0, min(x1, frame_width - 1))
            y1 = max(0, min(y1, frame_height - 1))
            x2 = max(x1 + 1, min(x2, frame_width))
            y2 = max(y1 + 1, min(y2, frame_height))

            detections.append(
                {
                    "raw_label": label,
                    "label": format_display_label(label),
                    "confidence": float(round(confidence, 4)),
                    "bbox": {
                        "x": int(x1),
                        "y": int(y1),
                        "width": int(x2 - x1),
                        "height": int(y2 - y1),
                    },
                }
            )

        return detections

    def _filter_target_detections(
        self,
        detections: list[dict[str, Any]],
        frame_width: int,
        frame_height: int,
    ) -> list[dict[str, Any]]:
        person_detections = [
            detection
            for detection in detections
            if detection["raw_label"] == PERSON_LABEL
        ]
        filtered: list[dict[str, Any]] = []

        for detection in detections:
            if detection["raw_label"] != self.target_label:
                continue
            if detection["confidence"] < max(
                self.confidence_threshold,
                self.target_min_confidence,
            ):
                continue
            if self._should_reject_target_detection(
                detection,
                person_detections,
                frame_width,
                frame_height,
            ):
                continue
            filtered.append(strip_raw_label(detection))

        return filtered

    def _should_reject_target_detection(
        self,
        detection: dict[str, Any],
        person_detections: list[dict[str, Any]],
        frame_width: int,
        frame_height: int,
    ) -> bool:
        bbox = detection["bbox"]
        bbox_area = bbox_area_pixels(bbox)
        frame_area = max(frame_width * frame_height, 1)
        area_ratio = bbox_area / frame_area
        aspect_ratio = bbox["height"] / max(bbox["width"], 1)

        if area_ratio > self.target_max_area_ratio:
            LOGGER.debug(
                "Rejecting %s detection because area_ratio=%.3f is too large",
                self.target_label,
                area_ratio,
            )
            return True

        if self.target_label == "bottle" and area_ratio > 0.10 and aspect_ratio < 0.75:
            LOGGER.debug(
                "Rejecting bottle detection because aspect_ratio=%.3f is too wide",
                aspect_ratio,
            )
            return True

        for person_detection in person_detections:
            overlap_ratio = overlap_area_ratio(
                bbox,
                person_detection["bbox"],
            )
            iou = intersection_over_union(bbox, person_detection["bbox"])
            person_bbox_area = max(bbox_area_pixels(person_detection["bbox"]), 1)
            relative_to_person = bbox_area / person_bbox_area
            is_large_person_like_box = relative_to_person >= 0.22 and aspect_ratio < 1.35
            is_heavily_merged_with_person = (
                iou >= self.person_overlap_iou and relative_to_person >= 0.16
            ) or (
                overlap_ratio >= 0.9 and is_large_person_like_box
            )
            if is_heavily_merged_with_person:
                LOGGER.debug(
                    "Rejecting %s detection because it overlaps with person iou=%.3f overlap_ratio=%.3f relative_to_person=%.3f",
                    self.target_label,
                    iou,
                    overlap_ratio,
                    relative_to_person,
                )
                return True

        return False


def clone_detections(detections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "label": detection["label"],
            "confidence": float(detection["confidence"]),
            "bbox": {
                "x": int(detection["bbox"]["x"]),
                "y": int(detection["bbox"]["y"]),
                "width": int(detection["bbox"]["width"]),
                "height": int(detection["bbox"]["height"]),
            },
        }
        for detection in detections
    ]


def strip_raw_label(detection: dict[str, Any]) -> dict[str, Any]:
    return {
        "label": detection["label"],
        "confidence": float(detection["confidence"]),
        "bbox": {
            "x": int(detection["bbox"]["x"]),
            "y": int(detection["bbox"]["y"]),
            "width": int(detection["bbox"]["width"]),
            "height": int(detection["bbox"]["height"]),
        },
    }


def format_display_label(label: str) -> str:
    return "plastic bottle" if label == "bottle" else label.replace("_", " ")


def bbox_area_pixels(bbox: dict[str, Any]) -> int:
    return max(int(bbox["width"]), 0) * max(int(bbox["height"]), 0)


def overlap_area_ratio(bbox_a: dict[str, Any], bbox_b: dict[str, Any]) -> float:
    overlap_area = intersection_area(bbox_a, bbox_b)
    bbox_a_area = max(bbox_area_pixels(bbox_a), 1)
    return overlap_area / bbox_a_area


def intersection_over_union(
    bbox_a: dict[str, Any],
    bbox_b: dict[str, Any],
) -> float:
    overlap_area = intersection_area(bbox_a, bbox_b)
    if overlap_area <= 0:
        return 0.0

    union_area = bbox_area_pixels(bbox_a) + bbox_area_pixels(bbox_b) - overlap_area
    if union_area <= 0:
        return 0.0
    return overlap_area / union_area


def intersection_area(bbox_a: dict[str, Any], bbox_b: dict[str, Any]) -> int:
    ax1 = int(bbox_a["x"])
    ay1 = int(bbox_a["y"])
    ax2 = ax1 + int(bbox_a["width"])
    ay2 = ay1 + int(bbox_a["height"])

    bx1 = int(bbox_b["x"])
    by1 = int(bbox_b["y"])
    bx2 = bx1 + int(bbox_b["width"])
    by2 = by1 + int(bbox_b["height"])

    overlap_width = max(0, min(ax2, bx2) - max(ax1, bx1))
    overlap_height = max(0, min(ay2, by2) - max(ay1, by1))
    return overlap_width * overlap_height
