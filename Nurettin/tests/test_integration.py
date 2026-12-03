import json
import socket
import struct
import threading
import pytest

from pathlib import Path
from unittest.mock import Mock

from main import run_device
from config import FM_SERVICE, GPS_SERVICE
from services.adb_service import ADBService
from services.fm_service import FMService
from services.rds_store import RDSStore


class FakeAndroid:
    def __init__(self, port):
        self.port = port
        self.frequency = 103000
        self.fm_on = False
        self.gps_on = False
        self.rds_on = False
        self.streaming = False
        self.responses = {}
        self.actions = []
        self.forwarded = False
        self.events = [{
            "event_id": "00000000-0000-4000-8000-000000000001",
            "seq": 1,
            "ps": "TEST FM",
        }]

    def run(self, *args, **kwargs):
        if args[:3] == ("shell", "am", "startservice"):
            service = args[args.index("-n") + 1]
            action = args[args.index("action") + 1]
            request_id = args[args.index("request_id") + 1]
            sequence = int(args[args.index("sequence") + 1])

            self.actions.append((service, action))

            if service == FM_SERVICE:
                if action == "start":
                    self.fm_on = True
                elif action == "stop":
                    self.fm_on = False
                elif action == "tune":
                    self.frequency = int(
                        args[args.index("frequency_khz") + 1]
                    )
                elif action == "rds_on":
                    self.rds_on = True
                elif action == "ack":
                    seq = int(args[args.index("ack_seq") + 1])
                    self.events = [
                        e for e in self.events
                        if e["seq"] > seq
                    ]
                elif action == "audio_stream_start":
                    self.streaming = True
                elif action == "audio_stream_stop":
                    self.streaming = False

            elif service == GPS_SERVICE:
                if action == "start":
                    self.gps_on = True
                elif action == "stop":
                    self.gps_on = False

            self.responses[service] = [{
                "request_id": request_id,
                "sequence": sequence,
                "action": action,
                "ok": True,
            }]

            return "Starting service"

        if args[:4] == (
            "shell", "dumpsys", "activity", "service"
        ):
            service = args[4]

            if service == FM_SERVICE:
                data = {
                    "responses": self.responses.get(service, []),
                    "status_error": None,
                    "status_age_ms": 0,
                    "service": {
                        "desired_running": self.fm_on,
                        "wake_lock_held": self.fm_on,
                    },
                    "fm": {
                        "on": self.fm_on,
                        "rds_enabled": self.rds_on,
                        "rds_listener_registered": self.rds_on,
                        "status_error": None,
                        "frequency_khz": self.frequency,
                        "rssi_raw": 65,
                        "snr_raw": 20,
                    },
                    "rds": {
                        "ps": "TEST FM",
                        "rt": "Weather broadcast",
                        "receiving": self.rds_on,
                    },
                    "events": self.events.copy(),
                    "digital_audio": {
                        "state": (
                            "RUNNING" if self.streaming
                            else "STOPPED"
                        ),
                        "mode": "stream",
                        "cleanup_unconfirmed": False,
                        "port": 8080,
                        "session_id": "test-session",
                        "token": "0123456789abcdef0123456789abcdef",
                        "sample_rate": 44100,
                        "channels": 2,
                        "bits_per_sample": 16,
                        "encoding": "PCM_S16LE",
                        "source": 9,
                    },
                }

                return "FMWEATHER_JSON:" + json.dumps(data)

            data = {
                "responses": self.responses.get(service, []),
                "running": self.gps_on,
                "wake_lock_held": self.gps_on,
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

            return "FMGPS_JSON:" + json.dumps(data)

        if args == ("forward", "tcp:0", "tcp:8080"):
            self.forwarded = True
            return str(self.port)

        if args == (
            "forward", "--remove", f"tcp:{self.port}"
        ):
            self.forwarded = False
            return ""

        raise ValueError("Unexpected ADB command")


def serve_audio(listener, gap, errors):
    try:
        conn, _ = listener.accept()

        with conn:
            conn.settimeout(5)

            with conn.makefile("rb") as reader:
                assert reader.readline() == b"0123456789abcdef0123456789abcdef\n"

            conn.sendall(b"FMP1 test-session\n")

            frame = 0
            remaining = 44100

            while remaining:
                count = min(2048, remaining)
                pcm = bytes(count * 4)

                first_frame = frame

                if gap and frame > 0:
                    first_frame += 1

                conn.sendall(
                    struct.pack("!qI", first_frame, len(pcm))
                    + pcm
                )

                if gap and frame > 0:
                    break

                frame += count
                remaining -= count

    except Exception as exc:
        errors.append(exc)


@pytest.mark.parametrize("gap", [False, True])
def test_android_pipeline(tmp_path, monkeypatch, gap):
    errors = []

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)

        port = listener.getsockname()[1]
        android = FakeAndroid(port)

        monkeypatch.setattr(
            ADBService,
            "run",
            lambda self, *args, **kwargs:
                android.run(*args, **kwargs),
        )

        monkeypatch.setattr(
            "main.check_capacity",
            lambda *args: None,
        )

        worker = threading.Thread(
            target=serve_audio,
            args=(listener, gap, errors),
            daemon=True,
        )

        worker.start()

        try:
            if gap:
                with pytest.raises(ValueError, match="Audio gap"):
                    run_device(
                        "fake-device", 1, tmp_path,
                        frequency=101500,
                    )

                assert not list(
                    (tmp_path / "inbox").glob("*.json")
                )

                assert not list(
                    (tmp_path / "audio").glob("*.wav")
                )

            else:
                result = run_device(
                    "fake-device", 1, tmp_path,
                    frequency=101500,
                )

                job = json.loads(
                    result.read_text(encoding="utf-8")
                )

                assert job["metadata"]["demo"] is False
                assert job["metadata"]["frequency_khz"] == 101500
                assert job["metadata"]["station"] == "TEST FM"
                assert job["metadata"]["gps"]["position_valid"]
                assert job["audio"]["duration_seconds"] == 1.0
                assert Path(job["audio_path"]).exists()

                assert RDSStore(
                    tmp_path / "rds.db"
                ).count() == 1

                assert android.gps_on is False
                assert android.fm_on is False

                assert "0123456789abcdef0123456789abcdef" not in result.read_text(
                    encoding="utf-8"
                )

            assert android.streaming is False
            assert android.forwarded is False
            assert (FM_SERVICE, "ack") in android.actions
            assert android.events == []

        finally:
            worker.join(timeout=6)

        assert not worker.is_alive()
        assert not errors


def test_rds_ack_command():
    adb = Mock()

    FMService(adb).ack(15)

    adb.request.assert_called_once_with(
        FM_SERVICE,
        "FMWEATHER_JSON:",
        "ack",
        "--el",
        "ack_seq",
        "15",
    )


def test_invalid_ack_sequence():
    adb = Mock()

    for value in (-1, "15", True):
        with pytest.raises(ValueError):
            FMService(adb).ack(value)

    adb.request.assert_not_called()
