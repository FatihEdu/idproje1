import pytest
from unittest.mock import Mock, patch

import main as app


def test_capture_error_cleanup():
    with patch("main.prepare_device") as prepare, \
         patch("main.capture_device") as capture, \
         patch("main.shutdown_device") as shutdown:

        capture.side_effect = ConnectionError()

        with pytest.raises(ConnectionError):
            app.run_device("test-device", 10)

        shutdown.assert_called_once_with(
            prepare.return_value
        )


def test_cleanup_preserves_original_error():
    with patch("main.prepare_device"), \
         patch("main.capture_device") as capture, \
         patch("main.shutdown_device") as shutdown:

        capture.side_effect = ConnectionError("Audio lost")
        shutdown.side_effect = RuntimeError()

        with pytest.raises(ConnectionError, match="Audio lost"):
            app.run_device("test-device", 10)


def test_fm_stops_if_gps_fails():
    fm = Mock()
    gps = Mock()
    session = Mock()

    gps.stop.side_effect = RuntimeError()

    context = ("device", fm, gps, session, Mock())

    with pytest.raises(RuntimeError):
        app.shutdown_device(context)

    fm.stop.assert_called_once()


def test_unconfirmed_stream_prevents_shutdown():
    fm = Mock()
    gps = Mock()
    session = Mock()

    session.wait_state.side_effect = TimeoutError()

    context = ("device", fm, gps, session, Mock())

    with pytest.raises(TimeoutError):
        app.shutdown_device(context)

    fm.stop.assert_not_called()
    gps.stop.assert_not_called()
