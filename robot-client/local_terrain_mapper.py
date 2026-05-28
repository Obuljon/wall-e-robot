from __future__ import annotations

import base64
import logging
import math
import time
from io import BytesIO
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

from stereo_distance_estimator import find_snapshot_for_slot


LOGGER = logging.getLogger(__name__)

CELL_UNKNOWN = 0
CELL_SAFE = 1
CELL_OBSTACLE = 2
CELL_HOLE = 3
DEFAULT_DIRECTION_ORDER = ("front", "left", "right", "back")


class LocalTerrainMapper:
    def __init__(
        self,
        enabled: bool,
        front_left_camera_slot: int,
        front_right_camera_slot: int,
        back_left_camera_slot: int,
        back_right_camera_slot: int,
        baseline_cm: float,
        horizontal_fov_degrees: float,
        vertical_fov_degrees: float,
        min_disparity_px: float,
        radius_m: float,
        cell_size_m: float,
        min_depth_m: float,
        max_depth_m: float,
        camera_height_m: float,
        front_camera_pitch_degrees: float,
        back_camera_pitch_degrees: float,
        ground_tolerance_m: float,
        obstacle_height_m: float,
        hole_depth_m: float,
        publish_interval_ms: int,
        processing_width_px: int,
        sample_step_px: int,
        blocked_distance_m: float,
    ) -> None:
        self.enabled = enabled
        self.front_left_camera_slot = front_left_camera_slot
        self.front_right_camera_slot = front_right_camera_slot
        self.back_left_camera_slot = back_left_camera_slot
        self.back_right_camera_slot = back_right_camera_slot
        self.baseline_m = max(baseline_cm, 0.1) / 100.0
        self.horizontal_fov_degrees = max(horizontal_fov_degrees, 1.0)
        self.vertical_fov_degrees = max(vertical_fov_degrees, 1.0)
        self.min_disparity_px = max(min_disparity_px, 0.1)
        self.radius_m = max(radius_m, 1.0)
        self.cell_size_m = max(cell_size_m, 0.05)
        self.min_depth_m = max(min_depth_m, 0.05)
        self.max_depth_m = max(max_depth_m, self.min_depth_m + 0.1)
        self.camera_height_m = max(camera_height_m, 0.01)
        self.front_camera_pitch_radians = math.radians(front_camera_pitch_degrees)
        self.back_camera_pitch_radians = math.radians(back_camera_pitch_degrees)
        self.ground_tolerance_m = max(ground_tolerance_m, 0.01)
        self.obstacle_height_m = max(obstacle_height_m, 0.01)
        self.hole_depth_m = max(hole_depth_m, 0.01)
        self.publish_interval_ms = max(publish_interval_ms, 0)
        self.processing_width_px = max(processing_width_px, 96)
        self.sample_step_px = max(sample_step_px, 1)
        self.blocked_distance_m = max(blocked_distance_m, self.cell_size_m)
        self.width_cells = normalize_cell_count((self.radius_m * 2) / self.cell_size_m)
        self.height_cells = self.width_cells
        self.origin_col = self.width_cells // 2
        self.origin_row = self.height_cells // 2
        self._last_published_at_ms = 0.0

        LOGGER.info(
            "Terrain mapper enabled=%s radius=%.2fm cell=%.2fm front_pair=(%s,%s) back_pair=(%s,%s)",
            self.enabled,
            self.radius_m,
            self.cell_size_m,
            self.front_left_camera_slot,
            self.front_right_camera_slot,
            self.back_left_camera_slot,
            self.back_right_camera_slot,
        )

    def build_map(self, snapshots: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not self.enabled or cv2 is None:
            return None

        now_ms = time.monotonic() * 1000
        if (
            self.publish_interval_ms > 0
            and now_ms - self._last_published_at_ms < self.publish_interval_ms
        ):
            return None

        safe_votes = make_vote_grid(self.width_cells, self.height_cells)
        obstacle_votes = make_vote_grid(self.width_cells, self.height_cells)
        hole_votes = make_vote_grid(self.width_cells, self.height_cells)
        observed_votes = make_vote_grid(self.width_cells, self.height_cells)

        any_observation = False
        pair_configs = (
            (
                "front",
                self.front_left_camera_slot,
                self.front_right_camera_slot,
                1.0,
                1.0,
                self.front_camera_pitch_radians,
            ),
            (
                "back",
                self.back_left_camera_slot,
                self.back_right_camera_slot,
                -1.0,
                -1.0,
                self.back_camera_pitch_radians,
            ),
        )

        for (
            pair_name,
            left_slot,
            right_slot,
            forward_sign,
            lateral_sign,
            pitch_radians,
        ) in pair_configs:
            observed = self._accumulate_stereo_pair(
                pair_name=pair_name,
                left_snapshot=find_snapshot_for_slot(snapshots, left_slot),
                right_snapshot=find_snapshot_for_slot(snapshots, right_slot),
                safe_votes=safe_votes,
                obstacle_votes=obstacle_votes,
                hole_votes=hole_votes,
                observed_votes=observed_votes,
                forward_sign=forward_sign,
                lateral_sign=lateral_sign,
                pitch_radians=pitch_radians,
            )
            any_observation = any_observation or observed

        if not any_observation:
            return None

        cells = self._classify_cells(safe_votes, obstacle_votes, hole_votes)
        cells[self.origin_row][self.origin_col] = CELL_SAFE
        summary = self._build_summary(cells, observed_votes)
        preview = self._render_preview(cells)
        self._last_published_at_ms = now_ms

        return {
            "type": "terrain_map",
            "timestamp": iso_now_utc(),
            "radius_m": round(self.radius_m, 3),
            "cell_size_m": round(self.cell_size_m, 3),
            "width_cells": self.width_cells,
            "height_cells": self.height_cells,
            "origin": {
                "row": self.origin_row,
                "col": self.origin_col,
            },
            "cells": flatten_cells(cells),
            "summary": summary,
            "preview": preview,
        }

    def _accumulate_stereo_pair(
        self,
        pair_name: str,
        left_snapshot: dict[str, Any] | None,
        right_snapshot: dict[str, Any] | None,
        safe_votes: list[list[int]],
        obstacle_votes: list[list[int]],
        hole_votes: list[list[int]],
        observed_votes: list[list[int]],
        forward_sign: float,
        lateral_sign: float,
        pitch_radians: float,
    ) -> bool:
        if left_snapshot is None or right_snapshot is None:
            return False

        left_frame = left_snapshot.get("frame")
        right_frame = right_snapshot.get("frame")
        if left_frame is None or right_frame is None:
            return False

        left_gray = self._prepare_grayscale(left_frame)
        right_gray = self._prepare_grayscale(right_frame)
        if left_gray is None or right_gray is None:
            return False

        height = int(left_gray.shape[0])
        width = int(left_gray.shape[1])
        if width < 64 or height < 48:
            LOGGER.debug("Skipping %s terrain pair because frames are too small", pair_name)
            return False

        matcher = build_matcher(width)
        disparity = matcher.compute(left_gray, right_gray)

        focal_x_px = width / (
            2 * math.tan(math.radians(self.horizontal_fov_degrees) / 2)
        )
        focal_y_px = height / (
            2 * math.tan(math.radians(self.vertical_fov_degrees) / 2)
        )
        center_x = width / 2
        center_y = height / 2
        start_row = max(height // 3, 0)
        any_observed = False

        for y in range(start_row, height, self.sample_step_px):
            vertical_angle = pitch_radians + math.atan2(y - center_y, focal_y_px)
            tangent = math.tan(vertical_angle)
            if tangent <= 0:
                continue

            for x in range(0, width, self.sample_step_px):
                disparity_px = float(disparity[y, x]) / 16.0
                if disparity_px < self.min_disparity_px:
                    continue

                depth_m = (self.baseline_m * focal_x_px) / disparity_px
                if depth_m < self.min_depth_m or depth_m > self.max_depth_m:
                    continue

                forward_m = depth_m * forward_sign
                lateral_m = (((x - center_x) / focal_x_px) * depth_m) * lateral_sign
                row, col = self._grid_cell_for_point(forward_m, lateral_m)
                if row is None or col is None:
                    continue

                observed_votes[row][col] += 1
                any_observed = True
                height_from_ground_m = self.camera_height_m - (depth_m * tangent)
                point_class = self._classify_point(height_from_ground_m)

                if point_class == CELL_SAFE:
                    safe_votes[row][col] += 2
                    self._mark_ray_as_safe(safe_votes, row, col, stop_before_end=False)
                    continue

                if point_class == CELL_UNKNOWN:
                    continue

                self._mark_ray_as_safe(safe_votes, row, col, stop_before_end=True)
                if point_class == CELL_OBSTACLE:
                    obstacle_votes[row][col] += 3
                elif point_class == CELL_HOLE:
                    hole_votes[row][col] += 3

        if not any_observed:
            LOGGER.debug("Terrain mapper found no usable disparity points for %s pair", pair_name)

        return any_observed

    def _prepare_grayscale(self, frame: Any) -> Any | None:
        if cv2 is None or frame is None:
            return None

        height = int(frame.shape[0])
        width = int(frame.shape[1])
        if width <= 0 or height <= 0:
            return None

        if width > self.processing_width_px:
            scale = self.processing_width_px / width
            frame = cv2.resize(
                frame,
                (
                    max(int(width * scale), 1),
                    max(int(height * scale), 1),
                ),
            )

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        return cv2.equalizeHist(gray)

    def _classify_point(self, height_from_ground_m: float) -> int:
        if abs(height_from_ground_m) <= self.ground_tolerance_m:
            return CELL_SAFE
        if height_from_ground_m >= self.obstacle_height_m:
            return CELL_OBSTACLE
        if height_from_ground_m <= -self.hole_depth_m:
            return CELL_HOLE
        return CELL_UNKNOWN

    def _grid_cell_for_point(
        self,
        forward_m: float,
        lateral_m: float,
    ) -> tuple[int | None, int | None]:
        if abs(forward_m) > self.radius_m or abs(lateral_m) > self.radius_m:
            return None, None

        col = int((lateral_m + self.radius_m) / self.cell_size_m)
        row = int((self.radius_m - forward_m) / self.cell_size_m)
        if row < 0 or col < 0 or row >= self.height_cells or col >= self.width_cells:
            return None, None
        return row, col

    def _mark_ray_as_safe(
        self,
        safe_votes: list[list[int]],
        target_row: int,
        target_col: int,
        stop_before_end: bool,
    ) -> None:
        steps = max(
            abs(target_row - self.origin_row),
            abs(target_col - self.origin_col),
        )
        if steps <= 1:
            return

        limit = steps - 1 if stop_before_end else steps
        previous: tuple[int, int] | None = None

        for step in range(1, limit + 1):
            progress = step / steps
            row = round(self.origin_row + ((target_row - self.origin_row) * progress))
            col = round(self.origin_col + ((target_col - self.origin_col) * progress))
            if previous == (row, col):
                continue
            if row < 0 or col < 0 or row >= self.height_cells or col >= self.width_cells:
                continue
            safe_votes[row][col] += 1
            previous = (row, col)

    def _classify_cells(
        self,
        safe_votes: list[list[int]],
        obstacle_votes: list[list[int]],
        hole_votes: list[list[int]],
    ) -> list[list[int]]:
        cells = [
            [CELL_UNKNOWN for _ in range(self.width_cells)]
            for _ in range(self.height_cells)
        ]

        for row in range(self.height_cells):
            for col in range(self.width_cells):
                obstacle_score = obstacle_votes[row][col]
                hole_score = hole_votes[row][col]
                safe_score = safe_votes[row][col]

                if obstacle_score >= 2 and obstacle_score >= hole_score:
                    cells[row][col] = CELL_OBSTACLE
                elif hole_score >= 2:
                    cells[row][col] = CELL_HOLE
                elif safe_score >= 2:
                    cells[row][col] = CELL_SAFE

        return cells

    def _build_summary(
        self,
        cells: list[list[int]],
        observed_votes: list[list[int]],
    ) -> dict[str, Any]:
        safe_cells = 0
        obstacle_cells = 0
        hole_cells = 0
        total_cells = self.width_cells * self.height_cells
        clearance_m = {direction: self.radius_m for direction in DEFAULT_DIRECTION_ORDER}
        hazard_counts = {direction: 0 for direction in DEFAULT_DIRECTION_ORDER}
        observed_counts = {direction: 0 for direction in DEFAULT_DIRECTION_ORDER}

        for row, cell_row in enumerate(cells):
            for col, cell in enumerate(cell_row):
                forward_m, lateral_m = cell_center_for_indices(
                    row=row,
                    col=col,
                    radius_m=self.radius_m,
                    cell_size_m=self.cell_size_m,
                )
                direction = resolve_direction(forward_m, lateral_m)
                if observed_votes[row][col] > 0:
                    observed_counts[direction] += observed_votes[row][col]

                if cell == CELL_SAFE:
                    safe_cells += 1
                    continue
                if cell == CELL_OBSTACLE:
                    obstacle_cells += 1
                elif cell == CELL_HOLE:
                    hole_cells += 1
                else:
                    continue

                distance_m = math.hypot(forward_m, lateral_m)
                hazard_counts[direction] += 1
                clearance_m[direction] = min(clearance_m[direction], distance_m)

        mapped_cells = safe_cells + obstacle_cells + hole_cells
        unknown_cells = total_cells - mapped_cells
        observed_directions = [
            direction
            for direction in DEFAULT_DIRECTION_ORDER
            if observed_counts[direction] > 0
        ]
        blocked_directions = [
            direction
            for direction in observed_directions
            if clearance_m[direction] <= self.blocked_distance_m
        ]

        candidate_directions = observed_directions or list(DEFAULT_DIRECTION_ORDER)
        recommended_direction = max(
            candidate_directions,
            key=lambda direction: (
                clearance_m[direction],
                direction == "front",
                direction == "left",
            ),
        )
        dominant_hazard = "none"
        if obstacle_cells > hole_cells:
            dominant_hazard = "obstacle"
        elif hole_cells > 0:
            dominant_hazard = "hole"

        return {
            "safe_cells": safe_cells,
            "obstacle_cells": obstacle_cells,
            "hole_cells": hole_cells,
            "unknown_cells": unknown_cells,
            "coverage_ratio": round(mapped_cells / max(total_cells, 1), 3),
            "observed_directions": observed_directions,
            "blocked_directions": blocked_directions,
            "clearance_m": {
                direction: round(distance, 2)
                for direction, distance in clearance_m.items()
            },
            "hazard_counts": hazard_counts,
            "recommended_direction": recommended_direction,
            "dominant_hazard": dominant_hazard,
        }

    def _render_preview(self, cells: list[list[int]]) -> str | None:
        if Image is None or ImageDraw is None:
            return None

        cell_px = 8
        margin_px = 32
        image_size = (self.width_cells * cell_px) + (margin_px * 2)
        image = Image.new("RGB", (image_size, image_size), color=(16, 22, 31))
        draw = ImageDraw.Draw(image)

        colors = {
            CELL_UNKNOWN: (33, 44, 60),
            CELL_SAFE: (54, 162, 90),
            CELL_OBSTACLE: (214, 87, 45),
            CELL_HOLE: (53, 110, 201),
        }

        for row, cell_row in enumerate(cells):
            for col, cell in enumerate(cell_row):
                left = margin_px + (col * cell_px)
                top = margin_px + (row * cell_px)
                draw.rectangle(
                    (left, top, left + cell_px - 1, top + cell_px - 1),
                    fill=colors.get(cell, colors[CELL_UNKNOWN]),
                )

        center_x = margin_px + (self.origin_col * cell_px) + (cell_px // 2)
        center_y = margin_px + (self.origin_row * cell_px) + (cell_px // 2)
        draw.ellipse(
            (center_x - 8, center_y - 8, center_x + 8, center_y + 8),
            fill=(249, 223, 101),
            outline=(255, 255, 255),
            width=2,
        )
        draw.polygon(
            (
                center_x,
                center_y - 20,
                center_x - 7,
                center_y - 6,
                center_x + 7,
                center_y - 6,
            ),
            fill=(255, 255, 255),
        )

        for ring_m in range(1, int(self.radius_m) + 1):
            ring_radius_px = int((ring_m / self.cell_size_m) * cell_px)
            draw.ellipse(
                (
                    center_x - ring_radius_px,
                    center_y - ring_radius_px,
                    center_x + ring_radius_px,
                    center_y + ring_radius_px,
                ),
                outline=(66, 82, 104),
                width=1,
            )

        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")


def build_matcher(width: int) -> Any:
    if cv2 is None:  # pragma: no cover - guarded by caller
        raise RuntimeError("OpenCV is not available")

    num_disparities = max((((width // 4) + 15) // 16) * 16, 16)
    num_disparities = min(num_disparities, 160)
    block_size = 5
    return cv2.StereoSGBM_create(
        minDisparity=0,
        numDisparities=num_disparities,
        blockSize=block_size,
        P1=8 * block_size * block_size,
        P2=32 * block_size * block_size,
        disp12MaxDiff=1,
        uniquenessRatio=10,
        speckleWindowSize=50,
        speckleRange=2,
        preFilterCap=31,
        mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY,
    )


def make_vote_grid(width: int, height: int) -> list[list[int]]:
    return [[0 for _ in range(width)] for _ in range(height)]


def normalize_cell_count(raw_count: float) -> int:
    count = max(int(math.ceil(raw_count)), 3)
    return count if count % 2 == 1 else count + 1


def flatten_cells(cells: list[list[int]]) -> list[int]:
    return [cell for row in cells for cell in row]


def resolve_direction(forward_m: float, lateral_m: float) -> str:
    if forward_m >= abs(lateral_m):
        return "front"
    if -forward_m >= abs(lateral_m):
        return "back"
    if lateral_m >= abs(forward_m):
        return "left"
    return "right"


def cell_center_for_indices(
    row: int,
    col: int,
    radius_m: float,
    cell_size_m: float,
) -> tuple[float, float]:
    forward_m = radius_m - ((row + 0.5) * cell_size_m)
    lateral_m = ((col + 0.5) * cell_size_m) - radius_m
    return forward_m, lateral_m


def iso_now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
