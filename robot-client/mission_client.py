from __future__ import annotations

import asyncio
import logging
import math
from contextlib import suppress
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from config import Settings


LOGGER = logging.getLogger(__name__)
METERS_PER_DEGREE_LATITUDE = 111_320.0
SendCallback = Callable[[dict[str, Any]], Awaitable[None]]


class MissionClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.latitude = settings.sim_start_latitude
        self.longitude = settings.sim_start_longitude
        self.heading = settings.sim_start_heading
        self.speed = 0.0
        self.battery = 100
        self.active_mission_id: str | None = None
        self.current_waypoint_index: int | None = None
        self._location_task: asyncio.Task[None] | None = None
        self._movement_task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def start(self, send: SendCallback) -> None:
        if self._location_task is None or self._location_task.done():
            self._location_task = asyncio.create_task(self._publish_location_loop(send))

    async def stop(self) -> None:
        for task in (self._movement_task, self._location_task):
            if task is None:
                continue
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

        self._movement_task = None
        self._location_task = None
        self.current_waypoint_index = None
        self.speed = 0.0

    async def handle_backend_event(
        self,
        payload: dict[str, Any],
        send: SendCallback,
    ) -> bool:
        payload_type = payload.get("type")

        if payload_type == "mission_assigned":
            mission = payload.get("mission") or {}
            self.active_mission_id = mission.get("mission_id")
            LOGGER.info("Mission assigned: %s", self.active_mission_id)
            await send({"type": "instruction_request"})
            return True

        if payload_type == "mission_instruction":
            instruction = payload.get("instruction") or {}
            await self._handle_instruction(instruction, send)
            return True

        if payload_type == "mission_idle":
            await self._cancel_movement()
            return True

        return False

    async def _handle_instruction(
        self,
        instruction: dict[str, Any],
        send: SendCallback,
    ) -> None:
        mission_id = instruction.get("mission_id")
        waypoint = instruction.get("waypoint")
        status = instruction.get("status")

        if mission_id:
            self.active_mission_id = str(mission_id)

        if status in {"completed", "failed"} or waypoint is None:
            await self._cancel_movement()
            LOGGER.info("Mission instruction idle: %s", status or "no_status")
            return

        waypoint_index = int(waypoint.get("index", 0))
        if (
            self._movement_task is not None
            and not self._movement_task.done()
            and self.current_waypoint_index == waypoint_index
        ):
            return

        await self._cancel_movement()
        self.current_waypoint_index = waypoint_index
        self._movement_task = asyncio.create_task(
            self._move_to_waypoint(send, str(mission_id), waypoint),
        )

    async def _publish_location_loop(self, send: SendCallback) -> None:
        while True:
            await send(await self._location_payload())
            await asyncio.sleep(self.settings.gps_update_interval_seconds)

    async def _move_to_waypoint(
        self,
        send: SendCallback,
        mission_id: str,
        waypoint: dict[str, Any],
    ) -> None:
        target_latitude = float(waypoint["latitude"])
        target_longitude = float(waypoint["longitude"])
        waypoint_index = int(waypoint.get("index", 0))
        target_cell = waypoint.get("cell")
        step_interval_seconds = min(self.settings.gps_update_interval_seconds, 0.5)

        try:
            while True:
                async with self._lock:
                    distance, delta_latitude, delta_longitude = _distance_components_meters(
                        self.latitude,
                        self.longitude,
                        target_latitude,
                        target_longitude,
                    )

                    if distance <= self.settings.mission_arrival_threshold_meters:
                        self.latitude = target_latitude
                        self.longitude = target_longitude
                        self.speed = 0.0
                        break

                    step_distance = min(
                        self.settings.mission_sim_speed_mps * step_interval_seconds,
                        distance,
                    )
                    ratio = 0.0 if distance == 0 else step_distance / distance
                    self.latitude += (target_latitude - self.latitude) * ratio
                    self.longitude += (target_longitude - self.longitude) * ratio
                    self.heading = _heading_from_components(delta_latitude, delta_longitude)
                    self.speed = self.settings.mission_sim_speed_mps

                await asyncio.sleep(step_interval_seconds)

            await send(await self._location_payload())
            await send(
                {
                    "type": "mission_progress",
                    "mission_id": mission_id,
                    "event": "reached_waypoint",
                    "waypoint_index": waypoint_index,
                    "cell": target_cell,
                }
            )

            if target_cell is not None:
                await send(
                    {
                        "type": "mission_progress",
                        "mission_id": mission_id,
                        "event": "visited_cell",
                        "cell": target_cell,
                    }
                )

            await send({"type": "instruction_request"})
        except asyncio.CancelledError:
            async with self._lock:
                self.speed = 0.0
            raise

    async def _cancel_movement(self) -> None:
        self.current_waypoint_index = None
        self.speed = 0.0

        if self._movement_task is None:
            return

        if not self._movement_task.done():
            self._movement_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._movement_task

        self._movement_task = None

    async def _location_payload(self) -> dict[str, Any]:
        async with self._lock:
            return {
                "type": "location_update",
                "latitude": self.latitude,
                "longitude": self.longitude,
                "heading": self.heading,
                "speed": self.speed,
                "battery": self.battery,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }


def _distance_components_meters(
    latitude: float,
    longitude: float,
    target_latitude: float,
    target_longitude: float,
) -> tuple[float, float, float]:
    reference_latitude = (latitude + target_latitude) / 2.0
    delta_latitude = (target_latitude - latitude) * METERS_PER_DEGREE_LATITUDE
    delta_longitude = (target_longitude - longitude) * _meters_per_degree_longitude(
        reference_latitude
    )
    distance = math.hypot(delta_latitude, delta_longitude)
    return distance, delta_latitude, delta_longitude


def _heading_from_components(delta_latitude_meters: float, delta_longitude_meters: float) -> float:
    heading = math.degrees(math.atan2(delta_longitude_meters, delta_latitude_meters))
    return (heading + 360.0) % 360.0


def _meters_per_degree_longitude(latitude: float) -> float:
    return METERS_PER_DEGREE_LATITUDE * max(abs(math.cos(math.radians(latitude))), 0.01)
