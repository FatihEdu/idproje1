import pytest
import threading
from unittest.mock import Mock

from service_runner import run_loop


def test_service_loop():
    stop = threading.Event()
    capture = Mock()

    def perform_capture():
        if capture.call_count == 3:
            stop.set()
        return "test.json"

    capture.side_effect = perform_capture

    run_loop(capture, stop, pause=0)

    assert capture.call_count == 3


def test_service_stops_on_error():
    stop = threading.Event()

    capture = Mock(
        side_effect=ConnectionError("Disconnected")
    )

    with pytest.raises(ConnectionError):
        run_loop(capture, stop, pause=0)

    assert capture.call_count == 1


def test_service_already_stopped():
    stop = threading.Event()
    stop.set()

    capture = Mock()

    run_loop(capture, stop, pause=0)

    capture.assert_not_called()


def test_invalid_pause():
    with pytest.raises(ValueError):
        run_loop(
            Mock(),
            threading.Event(),
            pause=-1,
        )
