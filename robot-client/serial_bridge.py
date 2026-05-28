from __future__ import annotations

import json
import logging
from typing import Any

try:
    import serial  # type: ignore
except ImportError:  # pragma: no cover - optional until dependencies are installed
    serial = None


LOGGER = logging.getLogger(__name__)


class SerialBridge:
    def __init__(self, port: str | None, baud_rate: int) -> None:
        self.port = port
        self.baud_rate = baud_rate
        self._serial = None

    def connect(self) -> None:
        if not self.port:
            LOGGER.info("UART bridge disabled; PICO_SERIAL_PORT is empty")
            return

        if serial is None:
            LOGGER.warning("pyserial is not installed yet; UART bridge stays disabled")
            return

        try:
            self._serial = serial.Serial(self.port, self.baud_rate, timeout=0.5)
            LOGGER.info("Connected to Pico UART on %s", self.port)
        except Exception as error:  # pragma: no cover - hardware specific
            LOGGER.warning("Could not open serial port %s: %s", self.port, error)
            self._serial = None

    async def send(self, payload: dict[str, Any]) -> None:
        line = json.dumps(payload, separators=(",", ":")) + "\n"

        if self._serial is None:
            LOGGER.info("UART disabled, skipped payload: %s", line.strip())
            return

        self._serial.write(line.encode("utf-8"))
        self._serial.flush()

    def close(self) -> None:
        if self._serial is not None:
            self._serial.close()
            self._serial = None
