from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()
ROOT_DIR = Path(__file__).resolve().parent


@dataclass(slots=True)
class FfmpegCameraBridgeConfig:
    input_url: str
    device_index: int


@dataclass(slots=True)
class Settings:
    backend_ws_url: str
    robot_name: str
    robot_secret_key: str
    sim_start_latitude: float
    sim_start_longitude: float
    sim_start_heading: float
    gps_update_interval_seconds: float
    ros_enabled: bool
    ros_scan_topic: str
    lidar_min_distance_m: float
    lidar_max_distance_m: float
    mission_sim_speed_mps: float
    mission_arrival_threshold_meters: float
    pico_serial_port: str | None
    pico_baud_rate: int
    snapshot_interval: int
    camera_count: int
    camera_indices: tuple[int, ...]
    camera_probe_max_index: int
    camera_retry_interval_ms: int
    camera_mode: str
    camera_ffmpeg_bridges: tuple[FfmpegCameraBridgeConfig, ...]
    camera_ffmpeg_bin: str
    camera_ffmpeg_width: int
    camera_ffmpeg_height: int
    object_detection_enabled: bool
    object_detection_target_label: str
    object_detection_confidence: float
    object_detection_interval_ms: int
    object_detection_prototxt_path: str
    object_detection_weights_path: str
    object_detection_target_min_confidence: float
    object_detection_target_max_area_ratio: float
    object_detection_person_overlap_iou: float
    stereo_distance_enabled: bool
    stereo_left_camera_slot: int
    stereo_right_camera_slot: int
    stereo_baseline_cm: float
    stereo_horizontal_fov_degrees: float
    stereo_min_disparity_px: float
    stereo_log_interval_ms: int
    terrain_mapping_enabled: bool
    terrain_front_left_camera_slot: int
    terrain_front_right_camera_slot: int
    terrain_back_left_camera_slot: int
    terrain_back_right_camera_slot: int
    terrain_vertical_fov_degrees: float
    terrain_radius_m: float
    terrain_cell_size_m: float
    terrain_min_depth_m: float
    terrain_max_depth_m: float
    terrain_camera_height_m: float
    terrain_front_camera_pitch_degrees: float
    terrain_back_camera_pitch_degrees: float
    terrain_ground_tolerance_m: float
    terrain_obstacle_height_m: float
    terrain_hole_depth_m: float
    terrain_publish_interval_ms: int
    terrain_processing_width_px: int
    terrain_sample_step_px: int
    terrain_blocked_distance_m: float

    @classmethod
    def from_env(cls) -> "Settings":
        serial_port = normalize_optional_env(os.getenv("PICO_SERIAL_PORT"))
        configured_camera_indices = parse_camera_indices(os.getenv("CAMERA_INDICES"))
        configured_camera_ffmpeg_bridges = parse_camera_ffmpeg_bridges(
            os.getenv("CAMERA_FFMPEG_BRIDGES")
        )
        configured_camera_count = min(int(os.getenv("CAMERA_COUNT", "6")), 6)
        object_detection_confidence = float(
            os.getenv("OBJECT_DETECTION_CONFIDENCE", "0.55")
        )
        lidar_min_distance_m = max(float(os.getenv("LIDAR_MIN_DISTANCE_M", "0.05")), 0.0)
        lidar_max_distance_m = max(
            float(os.getenv("LIDAR_MAX_DISTANCE_M", "2.0")),
            lidar_min_distance_m,
        )

        if configured_camera_indices is not None:
            camera_indices = configured_camera_indices
            camera_count = len(camera_indices)
        elif configured_camera_ffmpeg_bridges:
            camera_indices = tuple(
                bridge.device_index
                for bridge in configured_camera_ffmpeg_bridges[:configured_camera_count]
            )
            camera_count = len(camera_indices)
        else:
            camera_count = configured_camera_count
            camera_indices = tuple(range(camera_count))

        return cls(
            backend_ws_url=os.getenv("BACKEND_WS_URL", "ws://localhost:8080/ws/robot"),
            robot_name=os.getenv("ROBOT_NAME", "wall-e-1"),
            robot_secret_key=os.getenv("ROBOT_SECRET_KEY", "replace-after-creating-robot"),
            sim_start_latitude=float(os.getenv("SIM_START_LATITUDE", "41.311081")),
            sim_start_longitude=float(os.getenv("SIM_START_LONGITUDE", "69.240562")),
            sim_start_heading=float(os.getenv("SIM_START_HEADING", "0")),
            gps_update_interval_seconds=max(
                float(os.getenv("GPS_UPDATE_INTERVAL_SECONDS", "2.0")),
                0.25,
            ),
            ros_enabled=normalize_boolean(
                os.getenv("ROS_ENABLED"),
                False,
            ),
            ros_scan_topic=os.getenv("ROS_SCAN_TOPIC", "/scan").strip() or "/scan",
            lidar_min_distance_m=lidar_min_distance_m,
            lidar_max_distance_m=lidar_max_distance_m,
            mission_sim_speed_mps=max(
                float(os.getenv("MISSION_SIM_SPEED_MPS", "1.2")),
                0.1,
            ),
            mission_arrival_threshold_meters=max(
                float(os.getenv("MISSION_ARRIVAL_THRESHOLD_METERS", "0.75")),
                0.1,
            ),
            pico_serial_port=serial_port if serial_port is not None else None,
            pico_baud_rate=int(os.getenv("PICO_BAUD_RATE", "115200")),
            snapshot_interval=int(os.getenv("SNAPSHOT_INTERVAL", "3")),
            camera_count=camera_count,
            camera_indices=camera_indices,
            camera_probe_max_index=max(
                int(os.getenv("CAMERA_PROBE_MAX_INDEX", "10")),
                0,
            ),
            camera_retry_interval_ms=max(
                int(os.getenv("CAMERA_RETRY_INTERVAL_MS", "5000")),
                0,
            ),
            camera_mode=normalize_camera_mode(os.getenv("CAMERA_MODE")),
            camera_ffmpeg_bridges=configured_camera_ffmpeg_bridges,
            camera_ffmpeg_bin=(os.getenv("CAMERA_FFMPEG_BIN", "ffmpeg").strip() or "ffmpeg"),
            camera_ffmpeg_width=max(
                int(os.getenv("CAMERA_FFMPEG_WIDTH", "1280")),
                1,
            ),
            camera_ffmpeg_height=max(
                int(os.getenv("CAMERA_FFMPEG_HEIGHT", "720")),
                1,
            ),
            object_detection_enabled=normalize_boolean(
                os.getenv("OBJECT_DETECTION_ENABLED"),
                True,
            ),
            object_detection_target_label=(
                os.getenv("OBJECT_DETECTION_TARGET_LABEL", "bottle").strip().lower()
                or "bottle"
            ),
            object_detection_confidence=object_detection_confidence,
            object_detection_interval_ms=max(
                int(os.getenv("OBJECT_DETECTION_INTERVAL_MS", "500")),
                0,
            ),
            object_detection_prototxt_path=str(
                resolve_relative_path(
                    os.getenv(
                        "OBJECT_DETECTION_PROTOTXT_PATH",
                        "models/deploy.prototxt",
                    )
                )
            ),
            object_detection_weights_path=str(
                resolve_relative_path(
                    os.getenv(
                        "OBJECT_DETECTION_WEIGHTS_PATH",
                        "models/mobilenet_iter_73000.caffemodel",
                    )
                )
            ),
            object_detection_target_min_confidence=float(
                os.getenv(
                    "OBJECT_DETECTION_TARGET_MIN_CONFIDENCE",
                    str(object_detection_confidence),
                )
            ),
            object_detection_target_max_area_ratio=float(
                os.getenv("OBJECT_DETECTION_TARGET_MAX_AREA_RATIO", "0.45")
            ),
            object_detection_person_overlap_iou=float(
                os.getenv("OBJECT_DETECTION_PERSON_OVERLAP_IOU", "0.18")
            ),
            stereo_distance_enabled=normalize_boolean(
                os.getenv("STEREO_DISTANCE_ENABLED"),
                True,
            ),
            stereo_left_camera_slot=max(
                int(os.getenv("STEREO_LEFT_CAMERA_SLOT", "0")),
                0,
            ),
            stereo_right_camera_slot=max(
                int(os.getenv("STEREO_RIGHT_CAMERA_SLOT", "1")),
                0,
            ),
            stereo_baseline_cm=float(os.getenv("STEREO_BASELINE_CM", "20")),
            stereo_horizontal_fov_degrees=float(
                os.getenv("STEREO_HORIZONTAL_FOV_DEGREES", "68")
            ),
            stereo_min_disparity_px=float(
                os.getenv("STEREO_MIN_DISPARITY_PX", "3")
            ),
            stereo_log_interval_ms=max(
                int(os.getenv("STEREO_LOG_INTERVAL_MS", "1000")),
                0,
            ),
            terrain_mapping_enabled=normalize_boolean(
                os.getenv("TERRAIN_MAPPING_ENABLED"),
                True,
            ),
            terrain_front_left_camera_slot=max(
                int(os.getenv("TERRAIN_FRONT_LEFT_CAMERA_SLOT", "0")),
                0,
            ),
            terrain_front_right_camera_slot=max(
                int(os.getenv("TERRAIN_FRONT_RIGHT_CAMERA_SLOT", "1")),
                0,
            ),
            terrain_back_left_camera_slot=max(
                int(os.getenv("TERRAIN_BACK_LEFT_CAMERA_SLOT", "2")),
                0,
            ),
            terrain_back_right_camera_slot=max(
                int(os.getenv("TERRAIN_BACK_RIGHT_CAMERA_SLOT", "3")),
                0,
            ),
            terrain_vertical_fov_degrees=float(
                os.getenv("TERRAIN_VERTICAL_FOV_DEGREES", "42")
            ),
            terrain_radius_m=float(os.getenv("TERRAIN_RADIUS_M", "5.0")),
            terrain_cell_size_m=float(os.getenv("TERRAIN_CELL_SIZE_M", "0.25")),
            terrain_min_depth_m=float(os.getenv("TERRAIN_MIN_DEPTH_M", "0.35")),
            terrain_max_depth_m=float(os.getenv("TERRAIN_MAX_DEPTH_M", "5.0")),
            terrain_camera_height_m=float(os.getenv("TERRAIN_CAMERA_HEIGHT_M", "0.18")),
            terrain_front_camera_pitch_degrees=float(
                os.getenv("TERRAIN_FRONT_CAMERA_PITCH_DEGREES", "14")
            ),
            terrain_back_camera_pitch_degrees=float(
                os.getenv("TERRAIN_BACK_CAMERA_PITCH_DEGREES", "14")
            ),
            terrain_ground_tolerance_m=float(
                os.getenv("TERRAIN_GROUND_TOLERANCE_M", "0.12")
            ),
            terrain_obstacle_height_m=float(
                os.getenv("TERRAIN_OBSTACLE_HEIGHT_M", "0.18")
            ),
            terrain_hole_depth_m=float(os.getenv("TERRAIN_HOLE_DEPTH_M", "0.18")),
            terrain_publish_interval_ms=max(
                int(os.getenv("TERRAIN_PUBLISH_INTERVAL_MS", "1200")),
                0,
            ),
            terrain_processing_width_px=max(
                int(os.getenv("TERRAIN_PROCESSING_WIDTH_PX", "320")),
                96,
            ),
            terrain_sample_step_px=max(
                int(os.getenv("TERRAIN_SAMPLE_STEP_PX", "4")),
                1,
            ),
            terrain_blocked_distance_m=float(
                os.getenv("TERRAIN_BLOCKED_DISTANCE_M", "1.0")
            ),
        )


def normalize_optional_env(value: str | None) -> str | None:
    if value is None:
        return "/dev/ttyACM0"

    normalized = value.strip()
    if not normalized:
        return None

    if normalized.lower() in {"none", "null", "disabled", "off"}:
        return None

    return normalized


def normalize_camera_mode(value: str | None) -> str:
    normalized = (value or "auto").strip().lower()
    if normalized in {"mock", "auto"}:
        return normalized
    return "auto"


def normalize_boolean(value: str | None, default: bool) -> bool:
    if value is None:
        return default

    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


def resolve_relative_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return ROOT_DIR / path


def parse_camera_indices(value: str | None) -> tuple[int, ...] | None:
    if value is None or not value.strip():
        return None

    raw_parts = [part.strip() for part in value.split(",")]
    if any(not part for part in raw_parts):
        raise ValueError("CAMERA_INDICES must be a comma-separated list like '0,1'")

    indices = tuple(dict.fromkeys(int(part) for part in raw_parts))
    if any(index < 0 for index in indices):
        raise ValueError("CAMERA_INDICES cannot contain negative values")

    return indices[:6]


def parse_camera_ffmpeg_bridges(
    value: str | None,
) -> tuple[FfmpegCameraBridgeConfig, ...]:
    if value is None or not value.strip():
        return ()

    bridges: list[FfmpegCameraBridgeConfig] = []
    used_device_indices: set[int] = set()
    raw_specs = [spec.strip() for spec in value.split(";")]
    if any(spec == "" for spec in raw_specs):
        raise ValueError(
            "CAMERA_FFMPEG_BRIDGES must be a semicolon-separated list like "
            "'http://10.0.0.10:4747/video->11;http://10.0.0.11:4747/video->12'"
        )

    for raw_spec in raw_specs:
        input_url, separator, raw_device = raw_spec.partition("->")
        if separator == "":
            raise ValueError(
                "Each CAMERA_FFMPEG_BRIDGES item must use the format "
                "'input_url->video_index'"
            )

        normalized_url = input_url.strip()
        normalized_device = raw_device.strip()
        if not normalized_url or not normalized_device:
            raise ValueError(
                "Each CAMERA_FFMPEG_BRIDGES item must include both an input URL "
                "and a target video index"
            )

        device_index = parse_video_device_index(normalized_device)
        if device_index in used_device_indices:
            continue

        bridges.append(
            FfmpegCameraBridgeConfig(
                input_url=normalized_url,
                device_index=device_index,
            )
        )
        used_device_indices.add(device_index)

    return tuple(bridges[:6])


def parse_video_device_index(value: str) -> int:
    normalized = value.strip()
    if normalized.startswith("/dev/video"):
        normalized = normalized.removeprefix("/dev/video").strip()

    try:
        device_index = int(normalized)
    except ValueError as error:
        raise ValueError(
            "Video device must be an integer like '11' or a path like '/dev/video11'"
        ) from error

    if device_index < 0:
        raise ValueError("Video device index cannot be negative")

    return device_index
