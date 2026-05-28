from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

from serial_bridge import SerialBridge
from snapshot_scheduler import SnapshotScheduler


LOGGER = logging.getLogger(__name__)
SendCallback = Callable[[dict[str, Any]], Awaitable[None]]


class CommandHandler:
    def __init__(self, serial_bridge: SerialBridge, snapshot_scheduler: SnapshotScheduler) -> None:
        self.serial_bridge = serial_bridge
        self.snapshot_scheduler = snapshot_scheduler

    async def handle(self, payload: dict[str, Any], send: SendCallback) -> None:
        command = payload.get("cmd")
        LOGGER.info("Received backend command: %s", payload)

        if command in {"move", "stop", "arm"}:
            await self.serial_bridge.send(payload)
            return

        if command == "snapshot":
            await self.snapshot_scheduler.capture_all(
                send,
                width=int(payload.get("width", 640)),
                height=int(payload.get("height", 360)),
                camera_count=int(payload.get("camera_count", self.snapshot_scheduler.camera_count)),
            )
            return

        if command == "camera_stream":
            action = payload.get("action")

            if action == "start":
                await self.snapshot_scheduler.start_stream(
                    send,
                    fps=int(payload.get("fps", 3)),
                    width=int(payload.get("width", 640)),
                    height=int(payload.get("height", 360)),
                    camera_count=int(
                        payload.get("camera_count", self.snapshot_scheduler.camera_count)
                    ),
                )
                return

            if action == "stop":
                await self.snapshot_scheduler.stop_stream()
                return

            LOGGER.warning("Unsupported camera_stream action: %s", action)
            return

        LOGGER.warning("Unsupported command received: %s", command)
