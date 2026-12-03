import pytest
from unittest.mock import Mock

from service_runner import run_loop
from services.runtime_guard import CapacityError


def test_resume_after_queue_full():
    capture = Mock(side_effect=[
        CapacityError("Queue full"),
        "job.json"
    ])

    stop = Mock()
    stop.is_set.return_value = False
    stop.wait.side_effect = [False, True]

    run_loop(capture, stop, pause=2)

    assert capture.call_count == 2
    assert stop.wait.call_args_list[0].args == (5,)


def test_stop_while_queue_full():
    capture = Mock(side_effect=CapacityError("Queue full"))

    stop = Mock()
    stop.is_set.return_value = False
    stop.wait.return_value = True

    run_loop(capture, stop)

    assert capture.call_count == 1


def test_critical_error_still_propagates():
    capture = Mock(side_effect=ConnectionError("ADB lost"))

    stop = Mock()
    stop.is_set.return_value = False

    with pytest.raises(ConnectionError):
        run_loop(capture, stop)
