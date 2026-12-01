import pytest
from unittest.mock import Mock

from services.adb_service import ADBService
from services.fm_service import FMService
from services.gps_service import GPSService
from config import (
    FM_SERVICE,
    FM_JSON_PREFIX,
    GPS_SERVICE,
    GPS_JSON_PREFIX,
)


def test_parse_fm_json():
    result = ADBService.parse_json(
        'FMWEATHER_JSON: {"fm": {"on": true}}',
        FM_JSON_PREFIX,
    )
    assert result["fm"]["on"] is True


def test_missing_json_marker():
    with pytest.raises(ValueError):
        ADBService.parse_json(
            "Invalid output",
            FM_JSON_PREFIX,
        )


def test_fm_start():
    adb = Mock()
    FMService(adb).start()

    adb.request.assert_called_once_with(
        FM_SERVICE,
        FM_JSON_PREFIX,
        "start",
    )


def test_fm_tune():
    adb = Mock()
    FMService(adb).tune(103000)

    adb.request.assert_called_once_with(
        FM_SERVICE,
        FM_JSON_PREFIX,
        "tune",
        "--el",
        "frequency_khz",
        "103000",
    )


def test_invalid_frequency():
    with pytest.raises(ValueError):
        FMService(Mock()).tune(120000)


def test_invalid_frequency_step():
    with pytest.raises(ValueError):
        FMService(Mock()).tune(103025)


def test_rds_enable():
    adb = Mock()
    FMService(adb).rds_on()

    adb.request.assert_called_once_with(
        FM_SERVICE,
        FM_JSON_PREFIX,
        "rds_on",
    )


def test_gps_start():
    adb = Mock()
    GPSService(adb).start()

    adb.request.assert_called_once_with(
        GPS_SERVICE,
        GPS_JSON_PREFIX,
        "start",
    )


def test_gps_configure():
    adb = Mock()
    GPSService(adb).configure(1000)

    adb.request.assert_called_once_with(
        GPS_SERVICE,
        GPS_JSON_PREFIX,
        "configure",
        "--el",
        "interval_ms",
        "1000",
    )


def test_invalid_gps_interval():
    with pytest.raises(ValueError):
        GPSService(Mock()).configure(500)
