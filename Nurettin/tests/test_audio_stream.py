import io
import struct
import pytest

from services.audio_stream import (
    exact,
    chunks,
    handshake,
)


class FakeSocket:
    def __init__(self, data):
        self.data = io.BytesIO(data)
        self.sent = b""

    def recv(self, size):
        return self.data.read(min(size, 3))

    def sendall(self, data):
        self.sent += data


def packet(first_frame, payload):
    return struct.pack(
        "!qI", first_frame, len(payload)
    ) + payload


def test_exact_read():
    sock = FakeSocket(b"abcdefgh")
    assert exact(sock, 8) == b"abcdefgh"


def test_connection_closed():
    sock = FakeSocket(b"abc")

    with pytest.raises(ConnectionError):
        exact(sock, 8)


def test_handshake():
    sock = FakeSocket(b"FMP1 session123\n")

    handshake(sock, "session123", "test-token")

    assert sock.sent == b"test-token\n"


def test_invalid_handshake():
    sock = FakeSocket(b"INVALID\n")

    with pytest.raises(ConnectionError):
        handshake(sock, "session123", "test-token")


def test_valid_audio_packet():
    pcm = b"\x01\x00\x02\x00" * 4

    sock = FakeSocket(
        b"FMP1 session123\n" + packet(0, pcm)
    )

    stream = chunks(
        sock, "session123", "test-token"
    )

    assert next(stream) == (0, 0, pcm)


def test_audio_gap():
    pcm = b"\x00" * 16

    sock = FakeSocket(
        b"FMP1 session123\n"
        + packet(0, pcm)
        + packet(8, pcm)
    )

    stream = chunks(
        sock, "session123", "test-token"
    )

    assert next(stream)[1] == 0
    assert next(stream)[1] == 4


def test_invalid_packet_size():
    sock = FakeSocket(
        b"FMP1 session123\n"
        + struct.pack("!qI", 0, 9000)
    )

    with pytest.raises(ValueError):
        next(chunks(sock, "session123", "test-token"))


def test_invalid_frame_alignment():
    sock = FakeSocket(
        b"FMP1 session123\n"
        + packet(0, b"\x00" * 5)
    )

    with pytest.raises(ValueError):
        next(chunks(sock, "session123", "test-token"))


def test_out_of_order_packet():
    pcm = b"\x00" * 16

    sock = FakeSocket(
        b"FMP1 session123\n"
        + packet(0, pcm)
        + packet(2, pcm)
    )

    stream = chunks(
        sock, "session123", "test-token"
    )

    next(stream)

    with pytest.raises(ValueError):
        next(stream)
