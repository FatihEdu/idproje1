import pytest
from unittest.mock import Mock

from main import save_rds
from services.rds_store import RDSStore


def event(seq):
    return {
        "event_id": f"event-{seq}",
        "seq": seq,
        "kind": "rds_ps_rt",
    }


def test_ack_after_database_commit(tmp_path):
    store = RDSStore(tmp_path / "rds.db")
    fm = Mock()

    def verify_commit(seq):
        assert seq == 2
        assert RDSStore(store.database).count() == 2

    fm.ack.side_effect = verify_commit

    assert save_rds(
        store, "device1",
        {"events": [event(1), event(2)]}, fm
    ) == 2

    fm.ack.assert_called_once_with(2)


def test_no_ack_on_database_failure():
    store = Mock()
    store.save_events.side_effect = OSError()
    fm = Mock()

    with pytest.raises(OSError):
        save_rds(
            store, "device1",
            {"events": [event(1)]}, fm
        )

    fm.ack.assert_not_called()


def test_empty_page():
    store = Mock()
    fm = Mock()

    assert save_rds(
        store, "device1", {"events": []}, fm
    ) == 0

    store.save_events.assert_not_called()
    fm.ack.assert_not_called()


@pytest.mark.parametrize("events", [
    None,
    [event(2), event(1)],
    [event(1), event(1)],
    [event(0)],
    [event(True)],
    [event("1")],
    [event(i) for i in range(1, 130)],
])
def test_invalid_page(events):
    store = Mock()
    fm = Mock()

    with pytest.raises(ValueError):
        save_rds(
            store, "device1",
            {"events": events}, fm
        )

    store.save_events.assert_not_called()
    fm.ack.assert_not_called()


def test_ack_timeout_preserves_events(tmp_path):
    store = RDSStore(tmp_path / "rds.db")
    fm = Mock()
    fm.ack.side_effect = TimeoutError()

    snapshot = {"events": [event(1)]}

    with pytest.raises(TimeoutError):
        save_rds(store, "device1", snapshot, fm)

    assert store.count() == 1

    fm.ack.side_effect = None

    assert save_rds(
        store, "device1", snapshot, fm
    ) == 0

    assert store.count() == 1
