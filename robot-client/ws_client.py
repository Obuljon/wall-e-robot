from __future__ import annotations

import asyncio
import json
import logging
from contextlib import suppress
from typing import Any

import websockets

from command_handler import CommandHandler
from config import Settings
from mission_client import MissionClient
from ros_integration import RosLidarBridge
from snapshot_scheduler import SnapshotScheduler


LOGGER = logging.getLogger(__name__)


class RobotWebSocketClient:
    def __init__(
        self,
        settings: Settings,
        command_handler: CommandHandler,
        snapshot_scheduler: SnapshotScheduler,
        mission_client: MissionClient,
        lidar_bridge: RosLidarBridge,
    ) -> None:
        self.settings = settings
        self.command_handler = command_handler
        self.snapshot_scheduler = snapshot_scheduler
        self.mission_client = mission_client
        self.lidar_bridge = lidar_bridge

    async def run_forever(self) -> None:
        while True:
            try:
                await self._run_session()
            except Exception as error:  # pragma: no cover - depends on network/hardware
                LOGGER.warning("Robot websocket session ended: %s", error)
            await asyncio.sleep(3)

    async def _run_session(self) -> None:
        LOGGER.info("Connecting to backend at %s", self.settings.backend_ws_url)
        async with websockets.connect(self.settings.backend_ws_url) as websocket:
            await self._send(
                websocket,
                {
                    "type": "robot_connect",
                    "robot_name": self.settings.robot_name,
                    "secret_key": self.settings.robot_secret_key,
                    "camera_count": self.settings.camera_count,
                },
            )

            heartbeat_task = asyncio.create_task(self._heartbeat(websocket))
            lidar_task = asyncio.create_task(self._publish_lidar_loop(websocket))
            await self.mission_client.start(lambda event: self._send(websocket, event))

            try:
                async for raw_message in websocket:
                    payload = json.loads(raw_message)
                    payload_type = payload.get("type")

                    if await self.mission_client.handle_backend_event(
                        payload,
                        lambda event: self._send(websocket, event),
                    ):
                        continue
                    if payload_type == "command":
                        await self.command_handler.handle(
                            payload,
                            lambda event: self._send(websocket, event),
                        )
                    elif payload_type == "robot_connected":
                        LOGGER.info(
                            "Backend accepted robot connection: %s (%s)",
                            payload.get("name"),
                            payload.get("robot_id"),
                        )
                    elif payload_type == "error":
                        LOGGER.error(
                            "Backend returned an error for robot client: %s",
                            payload.get("message"),
                        )
                    else:
                        LOGGER.info("Received backend event: %s", payload)
            finally:
                heartbeat_task.cancel()
                lidar_task.cancel()
                with suppress(asyncio.CancelledError):
                    await heartbeat_task
                with suppress(asyncio.CancelledError):
                    await lidar_task
                await self.mission_client.stop()
                await self.snapshot_scheduler.stop_stream()

    async def _heartbeat(self, websocket: websockets.WebSocketClientProtocol) -> None:
        while True:
            await self._send(
                websocket,
                {
                    "type": "status",
                    "battery": 100,
                    "cpu_temp": 42.0,
                    "camera_count": self.settings.camera_count,
                },
            )
            await asyncio.sleep(30)

    async def _publish_lidar_loop(
        self,
        websocket: websockets.WebSocketClientProtocol,
    ) -> None:
        if not self.lidar_bridge.is_active:
            return

        last_sent_version = 0
        while True:
            version, payload = self.lidar_bridge.latest_payload()
            if payload is not None and version > last_sent_version:
                await self._send(websocket, payload)
                last_sent_version = version
            await asyncio.sleep(self.lidar_bridge.publish_interval_seconds)

    async def _send(
        self,
        websocket: websockets.WebSocketClientProtocol,
        payload: dict[str, Any],
    ) -> None:
        await websocket.send(json.dumps(make_json_safe(payload)))


def make_json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): make_json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [make_json_safe(item) for item in value]

    if isinstance(value, tuple):
        return [make_json_safe(item) for item in value]

    if hasattr(value, "item") and callable(value.item):
        try:
            return make_json_safe(value.item())
        except Exception:  # pragma: no cover - defensive fallback
            pass

    return value
