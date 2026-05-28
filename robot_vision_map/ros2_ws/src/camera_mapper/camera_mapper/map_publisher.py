from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable

from geometry_msgs.msg import Pose
from nav_msgs.msg import MapMetaData, OccupancyGrid
import numpy as np


UNKNOWN_VALUE = -1
FREE_VALUE = 0
OCCUPIED_VALUE = 100


@dataclass(slots=True)
class StereoMapConfig:
    baseline_m: float
    horizontal_fov_degrees: float
    vertical_fov_degrees: float
    camera_height_m: float
    camera_pitch_degrees: float
    map_radius_m: float
    resolution_m: float
    min_depth_m: float
    max_depth_m: float
    min_disparity_px: float
    ground_tolerance_m: float
    obstacle_height_threshold_m: float
    hole_depth_threshold_m: float
    processing_width_px: int
    sample_step_px: int
    occupied_vote_threshold: int
    free_vote_threshold: int
    stereo_min_disparity: int
    stereo_num_disparities: int
    stereo_block_size: int
    stereo_uniqueness_ratio: int
    stereo_speckle_window_size: int
    stereo_speckle_range: int
    stereo_disp12_max_diff: int


class StereoOccupancyProjector:
    def __init__(self, config: StereoMapConfig) -> None:
        self.config = config
        self.grid_cells = normalize_cell_count(
            (self.config.map_radius_m * 2.0) / self.config.resolution_m
        )
        self.center_row = self.grid_cells // 2
        self.center_col = self.grid_cells // 2
        self.origin_x = -self.config.map_radius_m
        self.origin_y = -self.config.map_radius_m
        self.max_extent_m = self.config.map_radius_m
        self._matcher_width: int | None = None
        self._matcher = None

    def project(
        self,
        cv2_module: Any,
        left_gray: np.ndarray,
        right_gray: np.ndarray,
    ) -> np.ndarray:
        left_prepared, right_prepared = self._prepare_pair(cv2_module, left_gray, right_gray)
        height, width = left_prepared.shape[:2]
        matcher = self._get_matcher(cv2_module, width)
        disparity = matcher.compute(left_prepared, right_prepared).astype(np.float32) / 16.0

        free_votes = np.zeros((self.grid_cells, self.grid_cells), dtype=np.uint16)
        occupied_votes = np.zeros((self.grid_cells, self.grid_cells), dtype=np.uint16)

        focal_x_px = width / (
            2.0 * math.tan(math.radians(self.config.horizontal_fov_degrees) / 2.0)
        )
        focal_y_px = height / (
            2.0 * math.tan(math.radians(self.config.vertical_fov_degrees) / 2.0)
        )
        center_x = width / 2.0
        center_y = height / 2.0
        pitch_radians = math.radians(self.config.camera_pitch_degrees)
        start_row = max(height // 3, 0)

        for y in range(start_row, height, self.config.sample_step_px):
            vertical_angle = pitch_radians + math.atan2(y - center_y, focal_y_px)
            tangent = math.tan(vertical_angle)
            if tangent <= 0:
                continue

            for x in range(0, width, self.config.sample_step_px):
                disparity_px = float(disparity[y, x])
                if not math.isfinite(disparity_px):
                    continue
                if disparity_px < self.config.min_disparity_px:
                    continue

                depth_m = (self.config.baseline_m * focal_x_px) / disparity_px
                if depth_m < self.config.min_depth_m or depth_m > self.config.max_depth_m:
                    continue

                forward_m = depth_m
                lateral_m = ((x - center_x) / focal_x_px) * depth_m
                cell = self._world_to_cell(forward_m, lateral_m)
                if cell is None:
                    continue

                row, col = cell
                height_from_ground_m = self.config.camera_height_m - (depth_m * tangent)
                point_state = classify_point(
                    height_from_ground_m=height_from_ground_m,
                    ground_tolerance_m=self.config.ground_tolerance_m,
                    obstacle_height_threshold_m=self.config.obstacle_height_threshold_m,
                    hole_depth_threshold_m=self.config.hole_depth_threshold_m,
                )

                self._mark_free_ray(free_votes, row, col)
                if point_state == "occupied":
                    occupied_votes[row, col] += 3
                elif point_state == "free":
                    free_votes[row, col] += 2

        grid = np.full(
            (self.grid_cells, self.grid_cells),
            UNKNOWN_VALUE,
            dtype=np.int8,
        )
        occupied_mask = occupied_votes >= self.config.occupied_vote_threshold
        free_mask = (
            (free_votes >= self.config.free_vote_threshold)
            & ~occupied_mask
        )
        grid[free_mask] = FREE_VALUE
        grid[occupied_mask] = OCCUPIED_VALUE
        grid[self.center_row, self.center_col] = FREE_VALUE
        return grid

    def _prepare_pair(
        self,
        cv2_module: Any,
        left_gray: np.ndarray,
        right_gray: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        left = left_gray
        right = right_gray
        target_width = min(
            max(self.config.processing_width_px, 96),
            int(left_gray.shape[1]),
            int(right_gray.shape[1]),
        )
        if int(left_gray.shape[1]) != target_width:
            scale = target_width / float(left_gray.shape[1])
            target_height = max(int(left_gray.shape[0] * scale), 1)
            left = cv2_module.resize(left_gray, (target_width, target_height))
        if int(right_gray.shape[1]) != target_width:
            scale = target_width / float(right_gray.shape[1])
            target_height = max(int(right_gray.shape[0] * scale), 1)
            right = cv2_module.resize(right_gray, (target_width, target_height))

        target_height = min(int(left.shape[0]), int(right.shape[0]))
        left = left[:target_height, :target_width]
        right = right[:target_height, :target_width]
        left = cv2_module.equalizeHist(cv2_module.GaussianBlur(left, (5, 5), 0))
        right = cv2_module.equalizeHist(cv2_module.GaussianBlur(right, (5, 5), 0))
        return left, right

    def _get_matcher(self, cv2_module: Any, width: int) -> Any:
        if self._matcher is not None and self._matcher_width == width:
            return self._matcher

        requested = max(self.config.stereo_num_disparities, 16)
        width_limited = max((width // 8) * 16, 16)
        num_disparities = min(requested, width_limited)
        if num_disparities % 16 != 0:
            num_disparities = max((num_disparities // 16) * 16, 16)
        if num_disparities <= 0:
            num_disparities = 16

        block_size = self.config.stereo_block_size
        if block_size % 2 == 0:
            block_size += 1
        block_size = max(block_size, 3)

        self._matcher = cv2_module.StereoSGBM_create(
            minDisparity=self.config.stereo_min_disparity,
            numDisparities=num_disparities,
            blockSize=block_size,
            P1=8 * block_size * block_size,
            P2=32 * block_size * block_size,
            disp12MaxDiff=self.config.stereo_disp12_max_diff,
            uniquenessRatio=self.config.stereo_uniqueness_ratio,
            speckleWindowSize=self.config.stereo_speckle_window_size,
            speckleRange=self.config.stereo_speckle_range,
            preFilterCap=63,
            mode=cv2_module.STEREO_SGBM_MODE_SGBM_3WAY,
        )
        self._matcher_width = width
        return self._matcher

    def _world_to_cell(self, x_m: float, y_m: float) -> tuple[int, int] | None:
        if abs(x_m) > self.max_extent_m or abs(y_m) > self.max_extent_m:
            return None

        col = int(math.floor((x_m - self.origin_x) / self.config.resolution_m))
        row = int(math.floor((y_m - self.origin_y) / self.config.resolution_m))
        if row < 0 or col < 0 or row >= self.grid_cells or col >= self.grid_cells:
            return None
        return row, col

    def _mark_free_ray(self, free_votes: np.ndarray, end_row: int, end_col: int) -> None:
        ray_cells = list(
            bresenham_cells(
                self.center_row,
                self.center_col,
                end_row,
                end_col,
            )
        )
        if not ray_cells:
            return

        for row, col in ray_cells[:-1]:
            free_votes[row, col] += 1


class OccupancyGridBuilder:
    def __init__(self, projector: StereoOccupancyProjector) -> None:
        self.projector = projector

    def build_message(self, grid: np.ndarray, stamp: Any, frame_id: str) -> OccupancyGrid:
        message = OccupancyGrid()
        message.header.stamp = stamp
        message.header.frame_id = frame_id
        message.info = MapMetaData()
        message.info.map_load_time = stamp
        message.info.resolution = float(self.projector.config.resolution_m)
        message.info.width = int(self.projector.grid_cells)
        message.info.height = int(self.projector.grid_cells)
        message.info.origin = Pose()
        message.info.origin.position.x = float(self.projector.origin_x)
        message.info.origin.position.y = float(self.projector.origin_y)
        message.info.origin.position.z = 0.0
        message.info.origin.orientation.w = 1.0
        message.data = grid.astype(np.int8).reshape(-1).tolist()
        return message


def classify_point(
    height_from_ground_m: float,
    ground_tolerance_m: float,
    obstacle_height_threshold_m: float,
    hole_depth_threshold_m: float,
) -> str:
    if abs(height_from_ground_m) <= ground_tolerance_m:
        return "free"
    if height_from_ground_m >= obstacle_height_threshold_m:
        return "occupied"
    if height_from_ground_m <= -hole_depth_threshold_m:
        return "occupied"
    return "unknown"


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
