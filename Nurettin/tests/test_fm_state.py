import pytest

from main import verify_fm_state


def snapshot():
    return {
        "fm": {
            "on": True,
            "frequency_khz": 103000,
            "rds_enabled": True,
            "rds_listener_registered": True,
            "status_error": None,
        }
    }


def test_valid_fm_state():
    assert verify_fm_state(
        snapshot(), 103000
    )["on"] is True


@pytest.mark.parametrize("field,value", [
    ("on", False),
    ("on", 1),
    ("frequency_khz", 101500),
    ("frequency_khz", "103000"),
    ("rds_enabled", False),
    ("rds_listener_registered", False),
    ("status_error", "BINDER_ERROR"),
])
def test_invalid_fm_state(field, value):
    data = snapshot()
    data["fm"][field] = value

    with pytest.raises(RuntimeError):
        verify_fm_state(data, 103000)


@pytest.mark.parametrize("data", [
    None,
    {},
    {"fm": None},
])
def test_missing_fm_state(data):
    with pytest.raises(ValueError):
        verify_fm_state(data, 103000)
