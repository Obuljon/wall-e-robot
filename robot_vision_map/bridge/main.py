from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
import math
import os
from threading import Lock, Thread
import time
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from nav_msgs.msg import OccupancyGrid
import rclpy
from rclpy.node import Node
import uvicorn


OCCUPIED_THRESHOLD = 50
BROADCAST_INTERVAL_SECONDS = 0.5


@dataclass(slots=True)
class BridgeConfig:
    map_topic: str
    host: str
    port: int
    allowed_origins: list[str]


def load_config() -> BridgeConfig:
    raw_origins = os.getenv("MAP_BRIDGE_ALLOWED_ORIGINS", "*")
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    if not origins:
        origins = ["*"]

    return BridgeConfig(
        map_topic=os.getenv("MAP_BRIDGE_TOPIC", "/map"),
        host=os.getenv("MAP_BRIDGE_HOST", "0.0.0.0"),
        port=int(os.getenv("MAP_BRIDGE_PORT", "8000")),
        allowed_origins=origins,
    )


class MapSnapshotStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._payload: dict[str, Any] | None = None
        self._last_update_monotonic = 0.0

    def update_from_message(self, message: OccupancyGrid) -> None:
        width = int(message.info.width)
        height = int(message.info.height)
        raw_data = list(message.data)
        rows_origin_bottom = [
            raw_data[row_index * width : (row_index + 1) * width]
            for row_index in range(height)
        ]
        rows_top_down = list(reversed(rows_origin_bottom))

        occupied_count = sum(1 for value in raw_data if value >= OCCUPIED_THRESHOLD)
        free_count = sum(1 for value in raw_data if 0 <= value < OCCUPIED_THRESHOLD)
        unknown_count = sum(1 for value in raw_data if value < 0)
        known_cells = occupied_count + free_count
        coverage_percentage = (free_count / known_cells) * 100.0 if known_cells else 0.0
        timestamp = stamp_to_iso(message.header.stamp)

        payload = {
            "type": "map_snapshot",
            "bridge_connected": True,
            "generated_at": iso_now(),
            "map": {
                "frame_id": message.header.frame_id,
                "timestamp": timestamp,
                "resolution_m": float(message.info.resolution),
                "width_cells": width,
                "height_cells": height,
                "origin": {
                    "x": round(float(message.info.origin.position.x), 4),
                    "y": round(float(message.info.origin.position.y), 4),
                    "theta": round(quaternion_to_yaw(message.info.origin.orientation), 4),
                },
                "occupied_cell_count": occupied_count,
                "free_cell_count": free_count,
                "unknown_cell_count": unknown_count,
                "coverage_percentage": round(coverage_percentage, 2),
                "grid": rows_top_down,
            },
        }

        with self._lock:
            self._payload = payload
            self._last_update_monotonic = time.monotonic()

    def as_payload(self) -> dict[str, Any]:
        with self._lock:
            payload = self._payload
            last_update_monotonic = self._last_update_monotonic

        age_ms = (
            round((time.monotonic() - last_update_monotonic) * 1000.0, 1)
            if last_update_monotonic > 0.0
            else None
        )
        if payload is None:
            return {
                "type": "map_snapshot",
                "bridge_connected": True,
                "generated_at": iso_now(),
                "map_age_ms": age_ms,
                "map": None,
            }

        payload_copy = dict(payload)
        payload_copy["generated_at"] = iso_now()
        payload_copy["map_age_ms"] = age_ms
        return payload_copy


class MapBridgeNode(Node):
    def __init__(self, map_topic: str, store: MapSnapshotStore) -> None:
        super().__init__("map_bridge")
        self._store = store
        self.create_subscription(OccupancyGrid, map_topic, self._on_map, 10)
        self.get_logger().info(f"FastAPI bridge subscribed to {map_topic}")

    def _on_map(self, message: OccupancyGrid) -> None:
        self._store.update_from_message(message)


class RosRuntime:
    def __init__(self, config: BridgeConfig, store: MapSnapshotStore) -> None:
        self._config = config
        self._store = store
        self._thread: Thread | None = None
        self._node: MapBridgeNode | None = None

    def start(self) -> None:
        if not rclpy.ok():
            rclpy.init(args=None)
        self._node = MapBridgeNode(self._config.map_topic, self._store)
        self._thread = Thread(target=self._spin, daemon=True)
        self._thread.start()

    def _spin(self) -> None:
        if self._node is None:
            return
        rclpy.spin(self._node)

    def stop(self) -> None:
        if self._node is not None:
            self._node.destroy_node()
            self._node = None
        if rclpy.ok():
            rclpy.shutdown()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        stale_connections: list[WebSocket] = []
        for websocket in tuple(self._connections):
            try:
                await websocket.send_json(payload)
            except Exception:
                stale_connections.append(websocket)
        for websocket in stale_connections:
            self.disconnect(websocket)

    @property
    def has_connections(self) -> bool:
        return bool(self._connections)


config = load_config()
store = MapSnapshotStore()
manager = ConnectionManager()
runtime = RosRuntime(config, store)


@asynccontextmanager
async def lifespan(_: FastAPI):
    runtime.start()
    broadcast_task = asyncio.create_task(_broadcast_loop())
    try:
        yield
    finally:
        broadcast_task.cancel()
        try:
            await broadcast_task
        except asyncio.CancelledError:
            pass
        runtime.stop()


app = FastAPI(title="robot-vision-map-bridge", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, Any]:
    payload = store.as_payload()
    return {
        "bridge_connected": payload["bridge_connected"],
        "has_map": payload["map"] is not None,
        "map_age_ms": payload.get("map_age_ms"),
    }


@app.get("/api/map/latest")
async def latest_map() -> dict[str, Any]:
    return store.as_payload()


@app.websocket("/ws/map")
async def map_stream(websocket: WebSocket) -> None:
    await manager.connect(websocket)
    try:
        await websocket.send_json(store.as_payload())
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)


async def _broadcast_loop() -> None:
    while True:
        if manager.has_connections:
            await manager.broadcast(store.as_payload())
        await asyncio.sleep(BROADCAST_INTERVAL_SECONDS)


def quaternion_to_yaw(orientation: Any) -> float:
    x = float(getattr(orientation, "x", 0.0))
    y = float(getattr(orientation, "y", 0.0))
    z = float(getattr(orientation, "z", 0.0))
    w = float(getattr(orientation, "w", 1.0))
    siny_cosp = 2.0 * (w * z + x * y)
    cosy_cosp = 1.0 - (2.0 * (y * y + z * z))
    return math.atan2(siny_cosp, cosy_cosp)


def stamp_to_iso(stamp: Any) -> str:
    seconds = float(getattr(stamp, "sec", 0))
    nanoseconds = float(getattr(stamp, "nanosec", 0))
    timestamp = seconds + (nanoseconds / 1_000_000_000.0)
    if timestamp <= 0:
        return iso_now()
    return datetime.fromtimestamp(timestamp, tz=UTC).isoformat()


def iso_now() -> str:
    return datetime.now(tz=UTC).isoformat()


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=config.host,
        port=config.port,
        reload=False,
    )
