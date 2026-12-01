import io
import wave
import struct
import pytest

from services.audio_capture import record_wav


class FakeSocket:
    def __init__(self, data):
        self.data = io.BytesIO(data)
        self.sent = b""

    def recv(self, size):
        return self.data.read(min(size, 7))

    def sendall(self, data):
        self.sent += data


def packet(first_frame, payload):
    return struct.pack(
        "!qI", first_frame, len(payload)
    ) + payload


def test_wav_creation(tmp_path):
    pcm = b"\x01\x00\x02\x00" * 8

    sock = FakeSocket(
        b"FMP1 session123\n" + packet(0, pcm)
    )

    output = tmp_path / "test.wav"

    record_wav(
        sock, "session123", "token123",
        output, 8
    )

    assert output.exists()

    with wave.open(str(output), "rb") as wav:
        assert wav.getframerate() == 44100
        assert wav.getnchannels() == 2
        assert wav.getsampwidth() == 2
        assert wav.getnframes() == 8
        assert wav.readframes(8) == pcm


def test_wav_exact_length(tmp_path):
    pcm = b"\x00" * 32

    sock = FakeSocket(
        b"FMP1 session123\n" + packet(0, pcm)
    )

    output = tmp_path / "test.wav"

    record_wav(
        sock, "session123", "token123",
        output, 4
    )

    with wave.open(str(output), "rb") as wav:
        assert wav.getnframes() == 4


def test_wav_audio_gap(tmp_path):
    pcm = b"\x00" * 16

    sock = FakeSocket(
        b"FMP1 session123\n"
        + packet(0, pcm)
        + packet(10, pcm)
    )

    output = tmp_path / "test.wav"

    with pytest.raises(ValueError):
        record_wav(
            sock, "session123", "token123",
            output, 8
        )

    assert not output.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_wav_connection_lost(tmp_path):
    sock = FakeSocket(
        b"FMP1 session123\n"
        + packet(0, b"\x00" * 16)
    )

    output = tmp_path / "test.wav"

    with pytest.raises(ConnectionError):
        record_wav(
            sock, "session123", "token123",
            output, 100
        )

    assert not output.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_invalid_frame_count(tmp_path):
    with pytest.raises(ValueError):
        record_wav(
            FakeSocket(b""),
            "session123", "token123",
            tmp_path / "test.wav", 0
        )
