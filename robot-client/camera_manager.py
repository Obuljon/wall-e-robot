from __future__ import annotations

import base64
from datetime import datetime
from io import BytesIO
import logging
import math
from pathlib import Path
import time
from typing import Any

try:
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - optional until dependencies are installed
    cv2 = None

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - optional until dependencies are installed
    Image = None
    ImageDraw = None

from object_detector import ObjectDetector


LOGGER = logging.getLogger(__name__)


class CameraManager:
    def __init__(
        self,
        camera_count: int,
        camera_mode: str = "auto",
        camera_indices: tuple[int, ...] | None = None,
        object_detector: ObjectDetector | None = None,
        camera_probe_max_index: int = 10,
        camera_retry_interval_ms: int = 5000,
    ) -> None:
        self.camera_count = min(camera_count, 6)
        self.camera_mode = camera_mode
        self.object_detector = object_detector
        self.camera_probe_max_index = max(camera_probe_max_index, 0)
        self.camera_retry_interval_ms = max(camera_retry_interval_ms, 0)
        self._device_hints: dict[int, dict[str, Any]] = {}
        self._preferred_device_indices: list[int] = []
        self._fallback_device_indices: list[int] = []
        self._refresh_device_hints()
        if camera_indices is None:
            self.camera_device_indices = self._default_device_indices(self.camera_count)
        else:
            self.camera_device_indices = self._normalize_device_indices(
                list(camera_indices[: self.camera_count])
            )
            self.camera_count = len(self.camera_device_indices)
        self._captures: dict[int, Any] = {}
        self._device_retry_after_ms: dict[int, float] = {}
        self._slot_retry_after_ms: dict[int, float] = {}
        self._slot_unavailable_devices: dict[int, int] = {}
        LOGGER.info(
            "Camera manager configured with mode=%s slots=%s devices=%s probe_max=%s retry_interval_ms=%s",
            self.camera_mode,
            self.camera_count,
            self.camera_device_indices,
            self.camera_probe_max_index,
            self.camera_retry_interval_ms,
        )
        self._log_device_diagnostics()
        if self._preferred_device_indices:
            LOGGER.info(
                "Usable video device candidates discovered: %s",
                self._preferred_device_indices,
            )
        additional_virtual_candidates = [
            device_index
            for device_index in self._fallback_device_indices
            if device_index not in self._preferred_device_indices
        ]
        if additional_virtual_candidates:
            LOGGER.info(
                "Additional virtual camera candidates discovered: %s",
                additional_virtual_candidates,
            )
        if self.camera_count >= 2 and len(self._fallback_device_indices) < 2:
            LOGGER.warning(
                "Stereo capture expects 2 usable cameras, but only %s candidate(s) were discovered: %s",
                len(self._fallback_device_indices),
                self._fallback_device_indices,
            )

    def camera_indices(self, requested_count: int | None = None) -> range:
        active_count = requested_count if requested_count is not None else self.camera_count
        return range(min(active_count, self.camera_count, 6))

    def capture_snapshot(self, cam_index: int, width: int, height: int) -> dict[str, Any] | None:
        if cam_index < 0 or cam_index >= self.camera_count:
            LOGGER.warning("Camera slot %s is out of range", cam_index)
            return None
        if not self._slot_ready_for_retry(cam_index):
            return None

        if self.camera_mode == "mock":
            data = self._render_mock_frame(cam_index, width, height)
            if not data:
                return None
            return {"data": data, "objects": [], "frame": None}

        if cv2 is None:
            LOGGER.debug("opencv is unavailable; camera slot %s is disabled", cam_index)
            return None

        capture = self._open_camera_for_slot(cam_index)
        if capture is None:
            return None
        device_index = self.camera_device_indices[cam_index]

        success, frame = capture.read()
        if not success:
            LOGGER.warning(
                "Camera slot %s (device %s) did not return a frame",
                cam_index,
                device_index,
            )
            self._mark_device_failed(device_index, capture)
            return None

        resized = cv2.resize(frame, (width, height))
        depth_frame = resized.copy()
        detections = self._detect_objects(resized, cam_index)
        if detections:
            resized = self.object_detector.annotate(resized, detections)
        success, encoded = cv2.imencode(
            ".jpg",
            resized,
            [int(cv2.IMWRITE_JPEG_QUALITY), 70],
        )

        if not success:
            LOGGER.warning(
                "Camera slot %s (device %s) frame encoding failed",
                cam_index,
                device_index,
            )
            return None

        return {
            "data": base64.b64encode(encoded.tobytes()).decode("utf-8"),
            "objects": detections,
            "frame": depth_frame,
        }

    def close_all(self) -> None:
        for capture in self._captures.values():
            capture.release()
        self._captures.clear()

    def _detect_objects(self, frame: Any, cam_index: int) -> list[dict[str, Any]]:
        if self.object_detector is None:
            return []

        return self.object_detector.detect(frame, cam_index)

    def _open_camera_for_slot(self, cam_index: int) -> Any | None:
        preferred_device_index = self.camera_device_indices[cam_index]
        self._refresh_device_hints()
        capture = None
        if self._is_openable_capture_device(
            preferred_device_index,
            allow_loopback=True,
        ):
            capture = self._open_camera(preferred_device_index)
        if capture is not None:
            self._slot_retry_after_ms.pop(cam_index, None)
            self._slot_unavailable_devices.pop(cam_index, None)
            return capture

        fallback_device_index = self._find_fallback_device_index(
            cam_index,
            preferred_device_index,
        )
        if fallback_device_index is None:
            self._mark_slot_unavailable(cam_index, preferred_device_index)
            return None

        LOGGER.warning(
            "Camera slot %s falling back from device %s to device %s",
            cam_index,
            preferred_device_index,
            fallback_device_index,
        )
        self.camera_device_indices[cam_index] = fallback_device_index
        fallback_capture = self._open_camera(fallback_device_index)
        if fallback_capture is None:
            self._mark_slot_unavailable(cam_index, preferred_device_index)
            return None

        self._slot_retry_after_ms.pop(cam_index, None)
        self._slot_unavailable_devices.pop(cam_index, None)
        return fallback_capture

    def _default_device_indices(self, camera_count: int) -> list[int]:
        candidates = unique_device_indices(
            self._preferred_device_indices + self._fallback_device_indices,
        )
        if len(candidates) < camera_count:
            candidates.extend(
                candidate
                for candidate in range(camera_count)
                if candidate not in candidates
            )
        return candidates[:camera_count]

    def _normalize_device_indices(self, configured_indices: list[int]) -> list[int]:
        if not configured_indices:
            return self._default_device_indices(self.camera_count)

        normalized_indices: list[int] = []
        used_indices: set[int] = set()

        for configured_index in configured_indices:
            resolved_index = self._resolve_device_index(configured_index, used_indices)
            normalized_indices.append(resolved_index)
            used_indices.add(resolved_index)

        return normalized_indices

    def _resolve_device_index(self, device_index: int, used_indices: set[int]) -> int:
        if not capture_device_node_exists(device_index):
            LOGGER.warning(
                "Configured camera device %s is missing (%s). If this should be an ffmpeg bridge target, create the loopback device first or update CAMERA_INDICES/CAMERA_FFMPEG_BRIDGES.",
                device_index,
                video_device_path(device_index),
            )

        if (
            self._is_openable_capture_device(device_index, allow_loopback=True)
            and device_index not in used_indices
        ):
            return device_index

        sibling_device_index = self._find_sibling_capture_index(
            device_index,
            used_indices,
            allow_loopback=True,
        )
        if sibling_device_index is not None:
            LOGGER.info(
                "Remapping configured camera device %s to sibling capture device %s",
                device_index,
                sibling_device_index,
            )
            return sibling_device_index

        fallback_device_index = next(
            (
                candidate_index
                for candidate_index in self._fallback_device_indices
                if candidate_index not in used_indices
            ),
            None,
        )
        if fallback_device_index is not None:
            LOGGER.info(
                "Remapping configured camera device %s to discovered capture device %s",
                device_index,
                fallback_device_index,
            )
            return fallback_device_index

        LOGGER.warning(
            "Configured camera device %s is not a usable capture stream and no replacement device was discovered",
            device_index,
        )
        return device_index

    def _find_sibling_capture_index(
        self,
        device_index: int,
        used_indices: set[int],
        allow_loopback: bool = False,
    ) -> int | None:
        hint = self._device_hints.get(device_index)
        if not hint:
            return None

        modalias = str(hint.get("modalias") or "").strip()
        name = str(hint.get("name") or "").strip()
        for candidate_index, candidate_hint in self._device_hints.items():
            if candidate_index in used_indices:
                continue
            if not self._is_openable_capture_device(
                candidate_index,
                allow_loopback=allow_loopback,
            ):
                continue
            if modalias and candidate_hint.get("modalias") == modalias:
                return candidate_index
            if name and candidate_hint.get("name") == name:
                return candidate_index
        return None

    def _is_usable_capture_device(self, device_index: int) -> bool:
        return is_usable_capture_device(device_index, self._device_hints)

    def _is_openable_capture_device(
        self,
        device_index: int,
        allow_loopback: bool = False,
    ) -> bool:
        return is_openable_capture_device(
            device_index,
            self._device_hints,
            allow_loopback=allow_loopback,
        )

    def _open_camera(self, device_index: int) -> Any | None:
        if not self._device_ready_for_retry(device_index):
            return None

        if not capture_device_node_exists(device_index):
            LOGGER.debug(
                "Skipping camera device %s because %s does not exist",
                device_index,
                video_device_path(device_index),
            )
            self._device_retry_after_ms[device_index] = (
                time.monotonic() * 1000
            ) + self.camera_retry_interval_ms
            return None

        capture = self._captures.get(device_index)
        if capture is not None and capture.isOpened():
            return capture

        if capture is not None:
            capture.release()

        capture = self._create_capture(device_index)
        if not capture.isOpened():
            if device_index not in self._device_retry_after_ms:
                LOGGER.warning("Camera device %s could not be opened", device_index)
            self._mark_device_failed(device_index, capture)
            capture.release()
            self._captures.pop(device_index, None)
            return None

        self._device_retry_after_ms.pop(device_index, None)
        self._apply_low_latency_settings(capture)
        if not self._prime_capture(capture):
            LOGGER.warning("Camera device %s opened but did not return usable frames", device_index)
            self._mark_device_failed(device_index, capture)
            return None

        self._captures[device_index] = capture
        return capture

    def _find_fallback_device_index(
        self,
        cam_index: int,
        preferred_device_index: int,
    ) -> int | None:
        used_device_indices = {
            device_index
            for index, device_index in enumerate(self.camera_device_indices)
            if index != cam_index
        }

        for candidate_device_index in self._candidate_probe_indices():
            if candidate_device_index == preferred_device_index:
                continue
            if candidate_device_index in used_device_indices:
                continue
            if candidate_device_index in self._captures:
                continue
            if not self._is_openable_capture_device(
                candidate_device_index,
                allow_loopback=True,
            ):
                sibling_index = self._find_sibling_capture_index(
                    candidate_device_index,
                    used_device_indices,
                    allow_loopback=True,
                )
                if sibling_index is None:
                    continue
                candidate_device_index = sibling_index
            if not self._device_ready_for_retry(candidate_device_index):
                continue

            capture = self._create_capture(candidate_device_index)
            if not capture.isOpened():
                capture.release()
                continue

            self._apply_low_latency_settings(capture)
            if not self._prime_capture(capture):
                LOGGER.warning(
                    "Skipping fallback camera device %s because it did not return usable frames",
                    candidate_device_index,
                )
                self._mark_device_failed(candidate_device_index, capture)
                continue
            self._captures[candidate_device_index] = capture
            self._device_retry_after_ms.pop(candidate_device_index, None)
            return candidate_device_index

        LOGGER.debug(
            "Camera slot %s could not find a fallback device for preferred index %s",
            cam_index,
            preferred_device_index,
        )
        return None

    def _candidate_probe_indices(self) -> list[int]:
        if self._device_hints:
            ordered_candidates = unique_device_indices(
                self._preferred_device_indices + self._fallback_device_indices,
            )
            ordered_candidates.extend(
                device_index
                for device_index in sorted(self._device_hints)
                if device_index not in ordered_candidates
            )
            return [
                device_index
                for device_index in ordered_candidates
                if device_index <= self.camera_probe_max_index
            ]

        return list(range(self.camera_probe_max_index + 1))

    def _log_device_diagnostics(self) -> None:
        for device_index in sorted(self._device_hints):
            hint = self._device_hints[device_index]
            LOGGER.info(
                "Video device %s name=%r stream_index=%s preferred=%s openable=%s loopback=%s",
                device_index,
                hint.get("name", ""),
                hint.get("stream_index"),
                self._is_usable_capture_device(device_index),
                self._is_openable_capture_device(device_index, allow_loopback=True),
                hint.get("is_loopback", False),
            )

    def _apply_low_latency_settings(self, capture: Any) -> None:
        if cv2 is None:
            return

        buffer_size = getattr(cv2, "CAP_PROP_BUFFERSIZE", None)
        if buffer_size is not None:
            capture.set(buffer_size, 1)

    def _create_capture(self, device_index: int) -> Any:
        if cv2 is None:  # pragma: no cover - guarded by caller
            raise RuntimeError("OpenCV is not available")

        candidate_sources: list[tuple[int | str, int | None]] = []
        v4l2_backend = getattr(cv2, "CAP_V4L2", None)
        device_path = f"/dev/video{device_index}"

        if v4l2_backend is not None:
            candidate_sources.append((device_index, v4l2_backend))
            candidate_sources.append((device_path, v4l2_backend))

        candidate_sources.append((device_index, None))
        candidate_sources.append((device_path, None))

        for source, backend in candidate_sources:
            try:
                capture = (
                    cv2.VideoCapture(source, backend)
                    if backend is not None
                    else cv2.VideoCapture(source)
                )
            except Exception as error:  # pragma: no cover - depends on local OpenCV build
                LOGGER.debug(
                    "Camera source %r backend=%s raised while opening: %s",
                    source,
                    backend,
                    error,
                )
                continue

            if capture.isOpened():
                return capture

            capture.release()

        return cv2.VideoCapture(device_index)

    def _prime_capture(self, capture: Any) -> bool:
        for _ in range(2):
            success, frame = capture.read()
            if success and frame is not None:
                return True
            time.sleep(0.03)
        return False

    def _mark_device_failed(self, device_index: int, capture: Any | None = None) -> None:
        self._device_retry_after_ms[device_index] = (
            time.monotonic() * 1000
        ) + self.camera_retry_interval_ms
        current_capture = capture if capture is not None else self._captures.get(device_index)
        if current_capture is not None:
            current_capture.release()
        self._captures.pop(device_index, None)

    def _mark_slot_unavailable(self, cam_index: int, preferred_device_index: int) -> None:
        next_retry_at_ms = (time.monotonic() * 1000) + self.camera_retry_interval_ms
        previously_unavailable_device = self._slot_unavailable_devices.get(cam_index)
        if previously_unavailable_device != preferred_device_index:
            LOGGER.warning(
                "Temporarily disabling camera slot %s because preferred device %s is unusable and no fallback capture device is available",
                cam_index,
                preferred_device_index,
            )
        self._slot_unavailable_devices[cam_index] = preferred_device_index
        self._slot_retry_after_ms[cam_index] = next_retry_at_ms

    def _slot_ready_for_retry(self, cam_index: int) -> bool:
        retry_at_ms = self._slot_retry_after_ms.get(cam_index)
        if retry_at_ms is None:
            return True
        if time.monotonic() * 1000 < retry_at_ms:
            return False

        LOGGER.info("Retrying previously unavailable camera slot %s", cam_index)
        self._slot_retry_after_ms.pop(cam_index, None)
        self._refresh_device_hints()
        return True

    def _device_ready_for_retry(self, device_index: int) -> bool:
        retry_at_ms = self._device_retry_after_ms.get(device_index)
        if retry_at_ms is None:
            return True
        if time.monotonic() * 1000 < retry_at_ms:
            return False

        self._device_retry_after_ms.pop(device_index, None)
        return True

    def _refresh_device_hints(self) -> None:
        self._device_hints = load_video_device_hints()
        self._preferred_device_indices = preferred_capture_device_indices(
            self._device_hints,
        )
        self._fallback_device_indices = capture_device_indices(
            self._device_hints,
            allow_loopback=True,
        )

    def _render_mock_frame(self, cam_index: int, width: int, height: int) -> str | None:
        if Image is None or ImageDraw is None:
            LOGGER.warning("Pillow is unavailable; mock camera frame cannot be rendered")
            return None

        image = Image.new("RGB", (width, height), color=(14, 23, 41))
        draw = ImageDraw.Draw(image)

        now = datetime.now().strftime("%H:%M:%S")
        tick = time.time() * 1.5
        accent_x = int((math.sin(tick) + 1) * 0.5 * max(width - 120, 1))
        accent_y = int((math.cos(tick * 0.8) + 1) * 0.5 * max(height - 120, 1))
        accent_color = (
            64 + (cam_index * 25) % 120,
            130 + (cam_index * 17) % 90,
            180,
        )

        draw.rectangle((0, 0, width, height), fill=(14, 23, 41))
        draw.rounded_rectangle((18, 18, width - 18, height - 18), radius=18, outline=(71, 85, 105), width=2)
        draw.rounded_rectangle(
            (accent_x, accent_y, min(accent_x + 120, width - 24), min(accent_y + 90, height - 24)),
            radius=16,
            fill=accent_color,
        )

        for y in range(0, height, 40):
            draw.line((0, y, width, y), fill=(22, 34, 57), width=1)

        draw.text((32, 34), "Wall-E Mock Camera", fill=(241, 245, 249))
        draw.text((32, 72), f"Camera {cam_index + 1}", fill=(148, 163, 184))
        draw.text((32, 104), f"Time {now}", fill=(148, 163, 184))
        draw.text((32, height - 54), "Mock mode is active because no local /dev/video device is available.", fill=(226, 232, 240))

        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=70)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")


def load_video_device_hints() -> dict[int, dict[str, Any]]:
    sysfs_root = Path("/sys/class/video4linux")
    if not sysfs_root.exists():
        return {}

    hints: dict[int, dict[str, Any]] = {}
    for entry in sysfs_root.glob("video*"):
        suffix = entry.name.removeprefix("video")
        if not suffix.isdigit():
            continue

        device_index = int(suffix)
        name = read_sysfs_text(entry / "name")
        modalias = read_sysfs_text(entry / "device" / "modalias")
        device_path = read_sysfs_realpath(entry / "device")
        stream_index = read_sysfs_int(entry / "index")
        hints[device_index] = {
            "name": name,
            "modalias": modalias,
            "device_path": device_path,
            "stream_index": stream_index,
            "is_loopback": "loopback" in name.lower(),
        }

    return hints


def preferred_capture_device_indices(
    device_hints: dict[int, dict[str, Any]],
) -> list[int]:
    return capture_device_indices(device_hints, allow_loopback=False)


def capture_device_indices(
    device_hints: dict[int, dict[str, Any]],
    allow_loopback: bool,
) -> list[int]:
    return sorted(
        device_index
        for device_index in device_hints
        if is_openable_capture_device(
            device_index,
            device_hints,
            allow_loopback=allow_loopback,
        )
    )


def is_usable_capture_device(
    device_index: int,
    device_hints: dict[int, dict[str, Any]],
) -> bool:
    return is_openable_capture_device(
        device_index,
        device_hints,
        allow_loopback=False,
    )


def is_openable_capture_device(
    device_index: int,
    device_hints: dict[int, dict[str, Any]],
    allow_loopback: bool,
) -> bool:
    hint = device_hints.get(device_index)
    if hint is None:
        return capture_device_node_exists(device_index)

    is_loopback = bool(hint.get("is_loopback"))
    if is_loopback and not allow_loopback:
        return False

    stream_index = hint.get("stream_index")
    if stream_index in (None, 0):
        return True

    group_key = video_device_group_key(hint)
    if not group_key:
        return True

    return not any(
        candidate_index != device_index
        and video_device_group_key(candidate_hint) == group_key
        and candidate_hint.get("stream_index") == 0
        and (
            allow_loopback or not bool(candidate_hint.get("is_loopback"))
        )
        for candidate_index, candidate_hint in device_hints.items()
    )


def unique_device_indices(device_indices: list[int]) -> list[int]:
    return list(dict.fromkeys(device_indices))


def video_device_group_key(hint: dict[str, Any]) -> str:
    device_path = str(hint.get("device_path") or "").strip()
    if device_path:
        return f"path:{device_path}"

    modalias = str(hint.get("modalias") or "").strip()
    name = str(hint.get("name") or "").strip()
    if modalias:
        return f"modalias:{modalias}|name:{name}"

    return f"name:{name}" if name else ""


def video_device_path(device_index: int) -> Path:
    return Path(f"/dev/video{device_index}")


def capture_device_node_exists(device_index: int) -> bool:
    return video_device_path(device_index).exists()


def read_sysfs_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def read_sysfs_realpath(path: Path) -> str:
    try:
        return str(path.resolve(strict=True))
    except OSError:
        return ""


def read_sysfs_int(path: Path) -> int | None:
    raw_value = read_sysfs_text(path)
    if not raw_value:
        return None
    try:
        return int(raw_value)
    except ValueError:
        return None
