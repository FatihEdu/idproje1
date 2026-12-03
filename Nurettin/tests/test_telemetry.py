import json
import threading
from unittest.mock import Mock, patch

import pytest
from services.telemetry import (collect, fm_fields, gps_fields, publish_latest,
                                post_sample, run_telemetry, snr_quality)


def radio(snr=20):
    return {"status_age_ms": 100, "status_error": None,
            "fm": {"on": True, "frequency_khz": 103000, "snr_raw": snr,
                   "rssi_raw": -78, "rds_reception_state": "RECEIVING"},
            "rds": {"receiving": True, "frequency_khz": 103000,
                    "ps": "TEST FM", "ps_age_ms": 100,
                    "pi": 123, "pi_age_ms": 100}}


def gps_fix():
    return {"session_id": "gps-1", "running": True, "gps_provider_enabled": True,
            "position": {"source": "GPS_PROVIDER", "valid": True, "state": "VALID",
                         "latitude": 0, "longitude": 0, "accuracy_m": 5, "fix_age_ms": 10},
            "time_quality": "GNSS_FIX_TIME", "time_source": "GPS_MONOTONIC",
            "time_estimate_usable": True, "time_estimated_utc": "2026-12-02T18:00:00Z"}


@pytest.mark.parametrize("value,expected", [(14.9,"bad"),(15,"medium"),(19.9,"medium"),
                                             (20,"good"),(None,None),(True,None),(float('nan'),None)])
def test_snr_quality(value, expected):
    assert snr_quality(value) == expected


@pytest.mark.parametrize("change", [{"status_age_ms":3001}, {"status_error":"ERROR"},
                                    {"status_age_ms":None}, {"fm":{"on":False}}])
def test_stale_radio(change):
    data = radio(); data.update(change)
    result = fm_fields(data)
    assert not result["valid"] and result["snr_raw"] is None
    assert result["rds"]["ps"] is None


def test_live_radio():
    result = fm_fields(radio())
    assert result["snr_quality"] == "good" and result["rds"]["ps"] == "TEST FM"


def test_rds_stale():
    data = radio(); data["fm"]["rds_reception_state"] = "STALE"
    assert fm_fields(data)["rds"]["ps"] is None


def test_gps_valid():
    result = gps_fields(gps_fix())
    assert result["position_valid"] and result["latitude"] == 0
    assert result["accuracy_m"] == 5 and result["time_estimate_usable"]
    assert not result["time_is_authoritative_utc"]


def test_no_fix_keeps_usable_nmea_time():
    data = gps_fix(); data["position"] = {"state":"NO_FIX"}
    data.update(time_quality="NMEA_TIME_UNVERIFIED", time_source="NMEA_MONOTONIC")
    result = gps_fields(data)
    assert result["latitude"] is None and result["time_estimate_usable"]
    assert result["time_quality"] == "NMEA_TIME_UNVERIFIED"


@pytest.mark.parametrize("change", [{"time_estimate_usable":False}, {"running":False},
                                    {"session_id":None}, {"time_estimated_utc":"bad"}])
def test_unusable_time(change):
    data = gps_fix(); data.update(change)
    result = gps_fields(data)
    assert not result["time_estimate_usable"] and result["time_estimated_utc"] is None


def test_collect_independent_failure():
    fm, gps = Mock(), Mock(); fm.status.side_effect = TimeoutError()
    gps.get_data.return_value = gps_fix()
    result = collect(fm, gps)
    assert result["fm"]["snr_raw"] is None and result["gps"]["position_valid"]
    assert result["errors"] == {"fm":"TimeoutError"}
    fm.get_data.assert_not_called()


def test_publish_latest(tmp_path):
    target = publish_latest({"sample_id":"one"}, tmp_path)
    publish_latest({"sample_id":"two"}, tmp_path)
    assert json.loads(target.read_text())["sample_id"] == "two"
    assert list(target.parent.iterdir()) == [target]


def test_http_post():
    with patch("services.telemetry.urlopen") as send:
        send.return_value.__enter__.return_value.status = 200
        post_sample({"schema_version":1}, "http://127.0.0.1:8000/telemetry")
        request = send.call_args.args[0]
        assert request.get_method() == "POST"
        assert json.loads(request.data) == {"schema_version":1}
        assert send.call_args.kwargs["timeout"] == 2


def test_loop_delivery(tmp_path):
    stop = threading.Event(); fm, gps = Mock(), Mock()
    fm.status.return_value = radio(); gps.get_data.return_value = gps_fix()
    with patch("services.telemetry.post_sample", side_effect=lambda *_: stop.set()) as send:
        run_telemetry(fm, gps, stop, tmp_path, url="http://localhost:8000/telemetry")
    send.assert_called_once()
    assert (tmp_path / "telemetry/latest.json").exists()
