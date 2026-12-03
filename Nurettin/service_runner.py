import argparse
import logging
import signal
import threading

from main import prepare_device, capture_device, shutdown_device, cleanup_after_error
from config import FREQUENCY_KHZ
from services.telemetry import telemetry_monitor
from services.runtime_guard import CapacityError


def run_loop(capture, stop_event, pause=2):
    if pause < 0:
        raise ValueError("Invalid pause")

    while not stop_event.is_set():
        try:
            result = capture()
        except CapacityError as exc:
            logging.warning("Capture paused: %s", exc)
            if stop_event.wait(max(5, pause)):
                break
            continue

        logging.info("STT job prepared: %s", result)

        if stop_event.wait(pause):
            break


def main():
    parser = argparse.ArgumentParser(
        description="FM Weather Continuous Service"
    )

    parser.add_argument("--serial", required=True)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--pause", type=int, default=2)

    parser.add_argument("--frequency-khz", type=int, default=FREQUENCY_KHZ)
    args = parser.parse_args()

    if not 1 <= args.seconds <= 300:
        parser.error("Seconds must be between 1 and 300")

    if args.pause < 0:
        parser.error("Pause cannot be negative")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    stop_event = threading.Event()

    def shutdown(signum, frame):
        stop_event.set()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    logging.info("FM Weather service starting")

    try:
        context = prepare_device(args.serial, frequency=args.frequency_khz)

        try:
            with telemetry_monitor(context[1], context[2]):
                run_loop(
                    lambda: capture_device(
                        context, args.seconds
                    ),
                    stop_event,
                    args.pause,
                )
        except Exception:
            cleanup_after_error(context)
            raise

        shutdown_device(context)

    except Exception as exc:
        logging.error(
            "Service stopped: %s. Manual inspection required.",
            type(exc).__name__,
        )
        return 1

    logging.info("Service stopped normally")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
