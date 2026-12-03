import pytest
from unittest.mock import Mock, patch

from main import verify_fm_state
from services.stream_session import StreamSession
from services.telemetry import fm_fields


@pytest.mark.parametrize("cleanup", [{}, {"cleanup_unconfirmed": False}])
def test_initial_android_idle(cleanup):
    fm = Mock()
    audio = {"state": "IDLE", "mode": None, **cleanup}
    fm.get_data.return_value = {"digital_audio": audio}
    assert StreamSession(fm).wait_state("STOPPED", allow_idle=True) == audio


@pytest.mark.parametrize("audio,allow_idle", [
    ({"state": "IDLE", "mode": None}, False),
    ({"state": "IDLE", "mode": None, "cleanup_unconfirmed": True}, True),
    ({"state": "IDLE", "mode": None, "cleanup_unconfirmed": None}, True),
    ({"state": "IDLE", "mode": None, "session_id": "old"}, True),
    ({"state": "IDLE", "mode": "stream"}, True),
    ({"state": "IDLE"}, True),
])
def test_unsafe_idle_rejected(audio, allow_idle):
    fm = Mock()
    fm.get_data.return_value = {"digital_audio": audio}
    with patch("services.stream_session.time.monotonic", side_effect=[0, 0, 0, 2]), \
         patch("services.stream_session.time.sleep"):
        with pytest.raises(TimeoutError):
            StreamSession(fm).wait_state("STOPPED", timeout=1, allow_idle=allow_idle)


def test_top_level_fm_error():
    snapshot = {"status_error": "BINDER_ERROR", "fm": {"on": True,
                "frequency_khz": 103000, "rds_enabled": True,
                "rds_listener_registered": True}}
    with pytest.raises(RuntimeError, match="readback"):
        verify_fm_state(snapshot, 103000)


def radio():
    return {"status_age_ms": 100, "status_error": None,
            "fm": {"on": True, "frequency_khz": 103000, "snr_raw": 23,
                   "rds_reception_state": "RECEIVING"},
            "rds": {"receiving": True, "frequency_khz": 103000,
                    "ps": "TEST FM", "ps_age_ms": 10,
                    "rt": "Old text", "rt_age_ms": 60001,
                    "pi": 123, "pi_age_ms": 10,
                    "ecc": 5, "ecc_age_ms": None}}


def test_rds_freshness_per_field():
    assert fm_fields(radio())["rds"] == {
        "ps": "TEST FM", "rt": None, "pi": 123, "ecc": None}


@pytest.mark.parametrize("change", [
    {"frequency_khz": 101500}, {"receiving": False}, {"receiving": None},
])
def test_wrong_station_or_inactive_rds(change):
    data = radio()
    data["rds"].update(change)
    assert all(v is None for v in fm_fields(data)["rds"].values())


def test_missing_and_invalid_rds_fields():
    data = radio()
    data["rds"].update(ps_age_ms=None, pi=True, rt_age_ms=-1, ecc_age_ms=True)
    assert all(v is None for v in fm_fields(data)["rds"].values())
