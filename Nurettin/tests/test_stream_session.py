import pytest
from unittest.mock import Mock, MagicMock, patch

from services.stream_session import StreamSession


def create_fm():
    fm = Mock()
    fm.adb.run.return_value = "45000"

    fm.get_data.side_effect = [
        {
            "digital_audio": {
                "state": "STOPPED",
                "cleanup_unconfirmed": False,
            }
        },
        {
            "digital_audio": {
                "state": "RUNNING",
                "mode": "stream",
                "port": 5000,
                "session_id": "session123",
                "token": "0123456789abcdef0123456789abcdef",
                "sample_rate": 44100,
                "channels": 2,
                "bits_per_sample": 16,
                "encoding": "PCM_S16LE",
                "source": 9,
            }
        },
        {
            "digital_audio": {
                "state": "STOPPED",
                "cleanup_unconfirmed": False,
            }
        },
    ]

    return fm


def test_successful_capture():
    fm = create_fm()

    with patch(
        "services.stream_session.connect_stream"
    ) as connect, patch(
        "services.stream_session.record_wav"
    ) as record:

        connect.return_value = MagicMock()
        record.return_value = "test.wav"

        result = StreamSession(fm).capture(
            "test.wav", 10
        )

        assert result == "test.wav"
        fm.stream_start.assert_called_once()
        fm.stream_stop.assert_called_once()

        fm.adb.run.assert_any_call(
            "forward", "tcp:0", "tcp:5000"
        )

        fm.adb.run.assert_any_call(
            "forward", "--remove", "tcp:45000"
        )

        connect.assert_called_once_with(45000)
        assert record.call_args.args[4] == 441000


def test_invalid_duration():
    fm = Mock()

    with pytest.raises(ValueError):
        StreamSession(fm).capture("test.wav", 0)

    fm.stream_start.assert_not_called()


def test_connection_failure_cleanup():
    fm = create_fm()

    with patch(
        "services.stream_session.connect_stream",
        side_effect=ConnectionError("Disconnected")
    ):
        with pytest.raises(ConnectionError):
            StreamSession(fm).capture("test.wav", 10)

    fm.stream_stop.assert_called_once()

    fm.adb.run.assert_any_call(
        "forward", "--remove", "tcp:45000"
    )


def test_unconfirmed_cleanup():
    fm = create_fm()
    fm.stream_stop.side_effect = TimeoutError()

    with patch(
        "services.stream_session.connect_stream"
    ), patch(
        "services.stream_session.record_wav"
    ):
        with pytest.raises(
            RuntimeError,
            match="cleanup unconfirmed"
        ):
            StreamSession(fm).capture("test.wav", 10)

    assert fm.adb.run.call_count == 1
    fm.stream_start.assert_called_once()


def test_unconfirmed_start():
    fm = create_fm()
    fm.stream_start.side_effect = TimeoutError()

    with pytest.raises(
        RuntimeError,
        match="Manual recovery required"
    ):
        StreamSession(fm).capture("test.wav", 10)

    fm.stream_start.assert_called_once()
    fm.adb.run.assert_not_called()


def test_state_timeout():
    fm = Mock()

    with pytest.raises(TimeoutError):
        StreamSession(fm).wait_state(
            "RUNNING", timeout=0
        )

    fm.get_data.assert_not_called()


def test_previous_session_unconfirmed():
    fm = Mock()
    service = StreamSession(fm)

    with patch.object(
        service,
        "wait_state",
        side_effect=TimeoutError(),
    ):
        with pytest.raises(TimeoutError):
            service.capture("test.wav", 10)

    fm.stream_start.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("token", 123),
        ("session_id", 123),
        ("token", ""),
        ("session_id", ""),
    ],
)
def test_invalid_session_credentials(field, value):
    fm = Mock()
    service = StreamSession(fm)

    audio = {
        "port": 8080,
        "session_id": "session123",
        "token": "0123456789abcdef0123456789abcdef",
        "sample_rate": 44100,
        "channels": 2,
        "bits_per_sample": 16,
        "encoding": "PCM_S16LE",
        "source": 9,
    }

    audio[field] = value

    with patch.object(
        service,
        "wait_state",
        side_effect=[{}, audio, {}],
    ):
        with pytest.raises(ValueError):
            service.capture("test.wav", 1)

    fm.stream_stop.assert_called_once()
    fm.adb.run.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("sample_rate", 48000),
        ("channels", 1),
        ("bits_per_sample", 24),
        ("encoding", "PCM_S16BE"),
        ("source", 1),
        ("token", "invalid"),
        ("token", "A" * 32),
        ("port", "8080"),
        ("port", True),
        ("port", 0),
    ],
)
def test_invalid_stream_format(field, value):
    fm = Mock()
    service = StreamSession(fm)

    audio = {
        "port": 8080,
        "session_id": "session123",
        "token": "0123456789abcdef0123456789abcdef",
        "sample_rate": 44100,
        "channels": 2,
        "bits_per_sample": 16,
        "encoding": "PCM_S16LE",
        "source": 9,
    }

    audio[field] = value

    with patch.object(
        service,
        "wait_state",
        side_effect=[{}, audio, {}],
    ):
        with pytest.raises(ValueError):
            service.capture("test.wav", 1)

    fm.stream_stop.assert_called_once()
    fm.adb.run.assert_not_called()
