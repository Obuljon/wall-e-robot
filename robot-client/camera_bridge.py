from __future__ import annotations

import logging
from pathlib import Path
import shutil
import subprocess
import time
from typing import Sequence

from config import FfmpegCameraBridgeConfig


LOGGER = logging.getLogger(__name__)


class FfmpegCameraBridgeManager:
    def __init__(
        self,
        bridges: Sequence[FfmpegCameraBridgeConfig],
        ffmpeg_bin: str,
        width: int,
        height: int,
    ) -> None:
        self._bridges = tuple(bridges)
        self._ffmpeg_bin = ffmpeg_bin
        self._width = max(width, 1)
        self._height = max(height, 1)
        self._processes: dict[int, subprocess.Popen[bytes]] = {}

    def start_all(self) -> None:
        if not self._bridges:
            return

        resolved_ffmpeg = shutil.which(self._ffmpeg_bin)
        if resolved_ffmpeg is None:
            LOGGER.warning(
                "Skipping ffmpeg camera bridges because binary %r was not found",
                self._ffmpeg_bin,
            )
            return

        self._ffmpeg_bin = resolved_ffmpeg
        for bridge in self._bridges:
            self._start_bridge(bridge)

    def stop_all(self) -> None:
        for device_index, process in list(self._processes.items()):
            self._stop_process(device_index, process)
        self._processes.clear()

    def _start_bridge(self, bridge: FfmpegCameraBridgeConfig) -> None:
        device_path = Path(f"/dev/video{bridge.device_index}")
        if not device_path.exists():
            LOGGER.warning(
                "Skipping ffmpeg camera bridge %s -> %s because the target device does not exist. Create it with v4l2loopback or point CAMERA_INDICES at a real /dev/videoN device.",
                bridge.input_url,
                device_path,
            )
            return

        existing_process = self._processes.get(bridge.device_index)
        if existing_process is not None and existing_process.poll() is None:
            return

        if existing_process is not None:
            self._stop_process(bridge.device_index, existing_process)

        command = [
            self._ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "warning",
            "-nostdin",
            "-fflags",
            "nobuffer",
            "-flags",
            "low_delay",
            "-i",
            bridge.input_url,
            "-vf",
            f"scale={self._width}:{self._height},format=yuv420p",
            "-f",
            "v4l2",
            str(device_path),
        ]

        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            LOGGER.warning(
                "Failed to start ffmpeg camera bridge %s -> %s: %s",
                bridge.input_url,
                device_path,
                error,
            )
            return

        time.sleep(0.2)
        exit_code = process.poll()
        if exit_code is not None:
            LOGGER.warning(
                "ffmpeg camera bridge %s -> %s exited immediately with code %s",
                bridge.input_url,
                device_path,
                exit_code,
            )
            return

        self._processes[bridge.device_index] = process
        LOGGER.info(
            "Started ffmpeg camera bridge %s -> %s with pid=%s",
            bridge.input_url,
            device_path,
            process.pid,
        )

    def _stop_process(
        self,
        device_index: int,
        process: subprocess.Popen[bytes],
    ) -> None:
        if process.poll() is not None:
            return

        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            LOGGER.warning(
                "Force killing ffmpeg camera bridge for /dev/video%s",
                device_index,
            )
            process.kill()
            process.wait(timeout=2)
