import pytest

from services.rds_store import RDSStore
from services.gps_validator import validate_gps


def test_rds_persistence(tmp_path):
    path = tmp_path / "rds.db"
    store = RDSStore(path)

    assert store.save_events(
        "device1",
        [{"event_id": 1, "ps": "TEST FM"}]
    ) == 1

    assert RDSStore(path).count() == 1


def test_rds_duplicate(tmp_path):
    store = RDSStore(tmp_path / "rds.db")
    events = [{"event_id": 1, "ps": "TEST FM"}]

    assert store.save_events("device1", events) == 1
    assert store.save_events("device1", events) == 0
    assert store.count() == 1


def test_rds_missing_id(tmp_path):
    store = RDSStore(tmp_path / "rds.db")

    with pytest.raises(ValueError):
        store.save_events(
            "device1",
            [{"event_id": 1}, {"ps": "TEST FM"}]
        )

    assert store.count() == 0


def test_rds_conflicting_id(tmp_path):
    store = RDSStore(tmp_path / "rds.db")
    store.save_events(
        "device1",
        [{"event_id": 1, "ps": "TEST FM"}]
    )

    with pytest.raises(ValueError):
        store.save_events(
            "device1",
            [{"event_id": 1, "ps": "OTHER FM"}]
        )


def gps_data():
    return {
        "running": True,
        "gps_provider_enabled": True,
        "position": {
            "valid": True,
            "state": "VALID",
            "source": "GPS_PROVIDER",
            "latitude": 41.01,
            "longitude": 28.97,
            "accuracy_m": 10,
            "fix_age_ms": 500,
        },
    }


def test_valid_gps():
    result = validate_gps(gps_data())

    assert result["position_valid"] is True
    assert result["latitude"] == 41.01


def test_expired_gps():
    data = gps_data()
    data["position"]["fix_age_ms"] = 130000

    result = validate_gps(data)

    assert result["position_valid"] is False
    assert result["latitude"] is None


def test_invalid_coordinates():
    data = gps_data()
    data["position"]["latitude"] = 150

    assert validate_gps(data)["position_valid"] is False


def test_gps_not_running():
    data = gps_data()
    data["running"] = False

    assert validate_gps(data)["position_valid"] is False


@pytest.mark.parametrize("source", [None, "", "NMEA"])
def test_invalid_gps_source(source):
    data = gps_data()
    data["position"]["source"] = source

    assert validate_gps(data)["position_valid"] is False


def test_missing_gps_source():
    data = gps_data()
    data["position"].pop("source")

    assert validate_gps(data)["position_valid"] is False
