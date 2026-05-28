from __future__ import annotations

import asyncio
import logging

from camera_bridge import FfmpegCameraBridgeManager
from camera_manager import CameraManager
from command_handler import CommandHandler
from config import Settings
from local_terrain_mapper import LocalTerrainMapper
from mission_client import MissionClient
from object_detector import ObjectDetector
from ros_integration import RosLidarBridge
from serial_bridge import SerialBridge
from snapshot_scheduler import SnapshotScheduler
from stereo_distance_estimator import StereoDistanceEstimator
from ws_client import RobotWebSocketClient


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


async def main() -> None:
    configure_logging()
    settings = Settings.from_env()

    serial_bridge = SerialBridge(settings.pico_serial_port, settings.pico_baud_rate)
    lidar_bridge = RosLidarBridge(settings)
    camera_bridge_manager = FfmpegCameraBridgeManager(
        settings.camera_ffmpeg_bridges,
        settings.camera_ffmpeg_bin,
        settings.camera_ffmpeg_width,
        settings.camera_ffmpeg_height,
    )
    camera_manager: CameraManager | None = None
    snapshot_scheduler: SnapshotScheduler | None = None

    try:
        serial_bridge.connect()
        lidar_bridge.start()
        camera_bridge_manager.start_all()

        object_detector = ObjectDetector(
            enabled=settings.object_detection_enabled,
            prototxt_path=settings.object_detection_prototxt_path,
            weights_path=settings.object_detection_weights_path,
            target_label=settings.object_detection_target_label,
            confidence_threshold=settings.object_detection_confidence,
            interval_ms=settings.object_detection_interval_ms,
            target_min_confidence=settings.object_detection_target_min_confidence,
            target_max_area_ratio=settings.object_detection_target_max_area_ratio,
            person_overlap_iou=settings.object_detection_person_overlap_iou,
        )
        camera_manager = CameraManager(
            settings.camera_count,
            settings.camera_mode,
            settings.camera_indices,
            object_detector,
            settings.camera_probe_max_index,
            settings.camera_retry_interval_ms,
        )
        stereo_distance_estimator = StereoDistanceEstimator(
            enabled=settings.stereo_distance_enabled,
            left_camera_slot=settings.stereo_left_camera_slot,
            right_camera_slot=settings.stereo_right_camera_slot,
            baseline_cm=settings.stereo_baseline_cm,
            horizontal_fov_degrees=settings.stereo_horizontal_fov_degrees,
            min_disparity_px=settings.stereo_min_disparity_px,
            log_interval_ms=settings.stereo_log_interval_ms,
        )
        terrain_mapper = LocalTerrainMapper(
            enabled=settings.terrain_mapping_enabled,
            front_left_camera_slot=settings.terrain_front_left_camera_slot,
            front_right_camera_slot=settings.terrain_front_right_camera_slot,
            back_left_camera_slot=settings.terrain_back_left_camera_slot,
            back_right_camera_slot=settings.terrain_back_right_camera_slot,
            baseline_cm=settings.stereo_baseline_cm,
            horizontal_fov_degrees=settings.stereo_horizontal_fov_degrees,
            vertical_fov_degrees=settings.terrain_vertical_fov_degrees,
            min_disparity_px=settings.stereo_min_disparity_px,
            radius_m=settings.terrain_radius_m,
            cell_size_m=settings.terrain_cell_size_m,
            min_depth_m=settings.terrain_min_depth_m,
            max_depth_m=settings.terrain_max_depth_m,
            camera_height_m=settings.terrain_camera_height_m,
            front_camera_pitch_degrees=settings.terrain_front_camera_pitch_degrees,
            back_camera_pitch_degrees=settings.terrain_back_camera_pitch_degrees,
            ground_tolerance_m=settings.terrain_ground_tolerance_m,
            obstacle_height_m=settings.terrain_obstacle_height_m,
            hole_depth_m=settings.terrain_hole_depth_m,
            publish_interval_ms=settings.terrain_publish_interval_ms,
            processing_width_px=settings.terrain_processing_width_px,
            sample_step_px=settings.terrain_sample_step_px,
            blocked_distance_m=settings.terrain_blocked_distance_m,
        )
        snapshot_scheduler = SnapshotScheduler(
            camera_manager,
            settings.snapshot_interval,
            settings.camera_count,
            stereo_distance_estimator,
            terrain_mapper,
        )
        command_handler = CommandHandler(serial_bridge, snapshot_scheduler)
        mission_client = MissionClient(settings)
        client = RobotWebSocketClient(
            settings,
            command_handler,
            snapshot_scheduler,
            mission_client,
            lidar_bridge,
        )
        await client.run_forever()
    finally:
        if snapshot_scheduler is not None:
            await snapshot_scheduler.stop_stream()
        if camera_manager is not None:
            camera_manager.close_all()
        camera_bridge_manager.stop_all()
        lidar_bridge.stop()
        serial_bridge.close()


if __name__ == "__main__":
    asyncio.run(main())
