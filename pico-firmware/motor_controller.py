try:
    from machine import PWM, Pin
except ImportError:  # pragma: no cover - desktop editing fallback
    PWM = Pin = object


class MotorController:
    def __init__(self) -> None:
        self.motors = []

    def move(self, direction: str, speed: int) -> None:
        print("motor move", direction, speed)

    def stop(self) -> None:
        print("motor stop")
