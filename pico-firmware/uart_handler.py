import json

from arm_controller import ArmController
from motor_controller import MotorController

try:
    from machine import UART
except ImportError:  # pragma: no cover - desktop editing fallback
    UART = None


class UartHandler:
    def __init__(self) -> None:
        self.motor_controller = MotorController()
        self.arm_controller = ArmController()
        self.uart = UART(0, 115200) if UART is not None else None

    def poll(self) -> None:
        if self.uart is None or not self.uart.any():
            return

        raw_line = self.uart.readline()
        if not raw_line:
            return

        payload = json.loads(raw_line.decode("utf-8"))
        self.dispatch(payload)

    def dispatch(self, payload: dict) -> None:
        command = payload.get("cmd")

        if command == "move":
            self.motor_controller.move(payload.get("dir", "stop"), payload.get("speed", 0))
        elif command == "stop":
            self.motor_controller.stop()
        elif command == "arm":
            self.arm_controller.act(payload.get("action", "idle"))
