import time

from uart_handler import UartHandler


def main() -> None:
    uart_handler = UartHandler()

    while True:
      uart_handler.poll()
      time.sleep_ms(20)


main()
