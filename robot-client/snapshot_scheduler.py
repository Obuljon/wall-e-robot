from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime, timezone
from typing import Awaitable, Callable

from camera_manager import CameraManager
from local_terrain_mapper import LocalTerrainMapper
from stereo_distance_estimator import StereoDistanceEstimator


SendCallback = Callable[[dict], Awaitable[None]]


class SnapshotScheduler:
    def __init__(
        self,
        camera_manager: CameraManager,
        interval: int,
        camera_count: int,
        stereo_distance_estimator: StereoDistanceEstimator | None = None,
        terrain_mapper: LocalTerrainMapper | None = None,
    ) -> None:
        self.camera_manager = camera_manager
        self.interval = interval
        self.camera_count = min(camera_count, 6)
        self.stereo_distance_estimator = stereo_distance_estimator
        self.terrain_mapper = terrain_mapper
        self._stream_task: asyncio.Task[None] | None = None

    async def start_stream(
        self,
        send: SendCallback,
        fps: int,
        width: int,
        height: int,
        camera_count: int,
    ) -> None:
        await self.stop_stream()
        active_camera_count = min(camera_count, self.camera_count, 6)
        self._stream_task = asyncio.create_task(
            self._run_stream(send, max(fps, 1), width, height, active_camera_count)
        )

    async def stop_stream(self) -> None:
        if self._stream_task is not None:
            self._stream_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._stream_task
            self._stream_task = None

        self.camera_manager.close_all()

    async def capture_all(
        self,
        send: SendCallback,
        width: int = 640,
        height: int = 360,
        camera_count: int | None = None,
    ) -> None:
        snapshots: list[dict] = []
        outbound_payloads: list[dict] = []

        for cam_index in self.camera_manager.camera_indices(camera_count):
            snapshot = self.camera_manager.capture_snapshot(cam_index, width, height)
            if not snapshot:
                continue

            payload = {
                "type": "snapshot",
                "cam_index": cam_index,
                "data": snapshot["data"],
                "objects": snapshot["objects"],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "width": width,
                "height": height,
            }
            snapshots.append({**payload, "frame": snapshot.get("frame")})
            outbound_payloads.append(payload)

        if self.stereo_distance_estimator is not None and snapshots:
            self.stereo_distance_estimator.log_estimate(snapshots)

        if self.terrain_mapper is not None and snapshots:
            terrain_map = self.terrain_mapper.build_map(snapshots)
            if terrain_map is not None:
                outbound_payloads.append(terrain_map)

        for payload in outbound_payloads:
            await send(payload)

    async def _run_stream(
        self,
        send: SendCallback,
        fps: int,
        width: int,
        height: int,
        camera_count: int,
    ) -> None:
        try:
            while True:
                await self.capture_all(
                    send,
                    width=width,
                    height=height,
                    camera_count=camera_count,
                )
                await asyncio.sleep(1 / fps)
        finally:
            self.camera_manager.close_all()
