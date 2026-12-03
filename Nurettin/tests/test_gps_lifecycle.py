import pytest
from unittest.mock import Mock, patch

import main as app
from services.gps_service import GPSService


def test_gps_confirmed_stop():
    adb = Mock()

    adb.run.return_value = (
        'FMGPS_JSON: {"running": false, "wake_lock_held": false}'
    )

    assert GPSService(adb).stop() is True


def test_gps_service_disappeared():
    adb = Mock()

    adb.request.side_effect = TimeoutError()
    adb.run.return_value = "No services match"

    assert GPSService(adb).stop() is True


def test_gps_still_running():
    adb = Mock()

    adb.run.return_value = (
        'FMGPS_JSON: {"running": true}'
    )

    with pytest.raises(RuntimeError):
        GPSService(adb).stop()


def test_gps_unknown_shutdown():
    adb = Mock()
    adb.run.return_value = "Unknown output"

    with pytest.raises(RuntimeError):
        GPSService(adb).stop()


def test_gps_stop_rejected():
    adb = Mock()
    adb.request.side_effect = RuntimeError()

    with pytest.raises(RuntimeError):
        GPSService(adb).stop()

    adb.run.assert_not_called()


def test_prepare_starts_gps(tmp_path):
    with patch("main.ADBService"), \
         patch("main.FMService") as fm, \
         patch("main.GPSService") as gps, \
         patch("main.StreamSession"), \
         patch("main.RDSStore"):

        fm.return_value.status.return_value = {
            "fm": {
                "on": True,
                "frequency_khz": 103000,
                "rds_enabled": True,
                "rds_listener_registered": True,
            }
        }

        app.prepare_device(
            "test-device", tmp_path
        )

        gps.return_value.start.assert_called_once()
        gps.return_value.configure.assert_called_once_with(
            1000
        )


def test_device_normal_shutdown():
    with patch("main.prepare_device") as prepare, \
         patch("main.capture_device") as capture, \
         patch("main.shutdown_device") as shutdown:

        capture.return_value = "test.json"

        result = app.run_device("test-device", 10)

        assert result == "test.json"

        shutdown.assert_called_once_with(
            prepare.return_value
        )
