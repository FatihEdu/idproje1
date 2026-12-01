import pytest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services.runtime_guard import (
    check_capacity,
    validate_frequency,
    MIN_FREE_BYTES,
)
from services.adb_service import ADBService
from config import FM_SERVICE, FM_JSON_PREFIX


def test_available_storage(tmp_path):
    with patch(
        "services.runtime_guard.shutil.disk_usage",
        return_value=SimpleNamespace(free=MIN_FREE_BYTES * 2),
    ):
        check_capacity(tmp_path, 60)


def test_insufficient_storage(tmp_path):
    with patch(
        "services.runtime_guard.shutil.disk_usage",
        return_value=SimpleNamespace(free=100),
    ):
        with pytest.raises(RuntimeError, match="disk space"):
            check_capacity(tmp_path, 60)


def test_full_queue(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()

    for i in range(100):
        (inbox / f"{i}.json").write_text("{}")

    with patch(
        "services.runtime_guard.shutil.disk_usage",
        return_value=SimpleNamespace(free=MIN_FREE_BYTES * 2),
    ):
        with pytest.raises(RuntimeError, match="queue is full"):
            check_capacity(tmp_path, 60)


def test_valid_frequency():
    assert validate_frequency(103000) == 103000


def test_invalid_frequency():
    with pytest.raises(ValueError):
        validate_frequency(103025)


def response(request_id="req-1", ok=True):
    return {
        "responses": [{
            "request_id": request_id,
            "sequence": 1,
            "action": "start",
            "ok": ok,
        }]
    }


def test_adb_confirmed_response():
    adb = ADBService("device1")
    adb.run = Mock()
    adb.dump = Mock(return_value=response())

    with patch(
        "services.adb_service.uuid.uuid4",
        return_value="req-1",
    ):
        result = adb.request(
            FM_SERVICE, FM_JSON_PREFIX, "start"
        )

    assert result["responses"][0]["ok"] is True


def test_adb_ignores_wrong_response():
    adb = ADBService("device1")
    adb.run = Mock()

    adb.dump = Mock(side_effect=[
        response("wrong-request"),
        response("req-1"),
    ])

    with patch(
        "services.adb_service.uuid.uuid4",
        return_value="req-1",
    ):
        result = adb.request(
            FM_SERVICE, FM_JSON_PREFIX, "start"
        )

    assert adb.dump.call_count == 2
    assert result["responses"][0]["request_id"] == "req-1"


def test_adb_rejected_command():
    adb = ADBService("device1")
    adb.run = Mock()
    adb.dump = Mock(return_value=response(ok=False))

    with patch(
        "services.adb_service.uuid.uuid4",
        return_value="req-1",
    ):
        with pytest.raises(RuntimeError):
            adb.request(
                FM_SERVICE, FM_JSON_PREFIX, "start"
            )
