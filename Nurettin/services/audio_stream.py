import socket
import struct

HEADER = struct.Struct("!qI")
MAX_PAYLOAD = 8192
FRAME_SIZE = 4


def exact(sock, size):
    data = bytearray()

    while len(data) < size:
        chunk = sock.recv(size - len(data))

        if not chunk:
            raise ConnectionError("Audio connection closed")

        data.extend(chunk)

    return bytes(data)


def read_line(sock, max_length=256):
    data = bytearray()

    while len(data) < max_length:
        char = exact(sock, 1)

        if char == b"\n":
            return data.decode("ascii")

        data.extend(char)

    raise ValueError("Handshake line too long")


def handshake(sock, session_id, token):
    if not token or "\n" in token or "\r" in token:
        raise ValueError("Invalid stream token")

    sock.sendall((token + "\n").encode("ascii"))

    response = read_line(sock)
    expected = f"FMP1 {session_id}"

    if response != expected:
        raise ConnectionError("Invalid stream handshake")


def chunks(sock, session_id, token):
    handshake(sock, session_id, token)

    expected_frame = None

    while True:
        header = exact(sock, HEADER.size)
        first_frame, size = HEADER.unpack(header)

        if size <= 0 or size > MAX_PAYLOAD:
            raise ValueError("Invalid audio packet size")

        if size % FRAME_SIZE != 0:
            raise ValueError("Invalid PCM frame alignment")

        pcm = exact(sock, size)

        gap_frames = 0

        if expected_frame is not None:
            gap_frames = first_frame - expected_frame

            if gap_frames < 0:
                raise ValueError("Out-of-order audio packet")

        expected_frame = first_frame + size // FRAME_SIZE

        yield first_frame, gap_frames, pcm


def connect_stream(port, timeout=10):
    if not 1 <= port <= 65535:
        raise ValueError("Invalid TCP port")

    return socket.create_connection(
        ("127.0.0.1", port),
        timeout=timeout,
    )
