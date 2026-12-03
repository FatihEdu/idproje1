import pytest
from unittest.mock import Mock

from services.fm_service import FMService
from services.gps_service import GPSService


def stopped_snapshot():
    return {
        "status_error": None,
        "status_age_ms": 10,
        "fm": {"on": False},
        "service": {"desired_running": False, "wake_lock_held": False},
        "digital_audio": {"state": "STOPPED", "cleanup_unconfirmed": False},
    }


@pytest.mark.parametrize("audio", [
    {"state": "STOPPED", "cleanup_unconfirmed": False},
    {"state": "IDLE", "mode": None},
])
def test_fm_stop_fresh_readback(audio):
    adb = Mock()
    snapshot = stopped_snapshot()
    snapshot["digital_audio"] = audio
    adb.request.side_effect = [{}, snapshot]
    assert FMService(adb).stop() == snapshot
    assert [c.args[2] for c in adb.request.call_args_list] == ["stop", "status"]


@pytest.mark.parametrize("change", [
    {"fm": {"on": True}},
    {"service": {"desired_running": True, "wake_lock_held": False}},
    {"service": {"desired_running": False, "wake_lock_held": True}},
    {"service": {"desired_running": False}},
    {"status_error": "BINDER_ERROR"},
    {"status_age_ms": 3001},
    {"status_age_ms": None},
    {"digital_audio": {"state": "RUNNING", "cleanup_unconfirmed": False}},
    {"digital_audio": {"state": "STOPPED", "cleanup_unconfirmed": True}},
    {"digital_audio": {"state": "IDLE", "mode": None, "session_id": "old"}},
])
def test_fm_stop_ack_is_not_enough(change):
    adb = Mock()
    snapshot = stopped_snapshot()
    snapshot.update(change)
    adb.request.side_effect = [{}, snapshot]
    with pytest.raises(RuntimeError, match="shutdown could not be confirmed"):
        FMService(adb).stop()


def test_fm_stop_rejected():
    adb = Mock()
    adb.request.side_effect = RuntimeError("stop rejected")
    with pytest.raises(RuntimeError, match="stop rejected"):
        FMService(adb).stop()
    assert adb.request.call_count == 1


@pytest.mark.parametrize("output", [
    'FMGPS_JSON: {"running": false, "wake_lock_held": true}',
    'FMGPS_JSON: {"running": false}',
    'FMGPS_JSON: {"running": false, "wake_lock_held": null}',
])
def test_gps_wake_lock_not_confirmed(output):
    adb = Mock()
    adb.run.return_value = output
    with pytest.raises(RuntimeError, match="GPS shutdown"):
        GPSService(adb).stop()
