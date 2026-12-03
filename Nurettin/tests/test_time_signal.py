from pathlib import Path
import math
import json
import struct
import wave

from services.time_signal import (
    scan_recording,
    publish_time_signals,
)
from services.stt_bridge import STTBridge


def create_wav(path, pattern=(.2, .2, .2, .2, .2, .5),
               frequency=1022.5):
    rate = 44100
    pcm = bytearray()

    for i in range(rate * 7):
        t = i / rate
        second = int(t)
        value = 0

        if second < len(pattern):
            if t - second < pattern[second]:
                value = round(
                    7000 * math.sin(
                        2 * math.pi * frequency * t
                    )
                )

        pcm.extend(struct.pack("<hh", value, value))

    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm)

    return path


def test_valid_time_signal(tmp_path):
    audio = create_wav(tmp_path / "radio.wav")
    matches = scan_recording(audio)

    assert len(matches) == 1
    assert len(matches[0]["tones"]) == 6


def test_silence_not_detected(tmp_path):
    audio = create_wav(
        tmp_path / "silence.wav", pattern=()
    )

    assert scan_recording(audio) == []


def test_wrong_frequency_not_detected(tmp_path):
    audio = create_wav(
        tmp_path / "wrong.wav", frequency=800
    )

    assert scan_recording(audio) == []


def test_incomplete_signal_not_detected(tmp_path):
    audio = create_wav(
        tmp_path / "incomplete.wav",
        pattern=(.2, .2, .2, .2, .2)
    )

    assert scan_recording(audio) == []


def test_separate_signal_channel(tmp_path):
    audio = create_wav(tmp_path / "radio.wav")

    metadata = {
        "station": "TEST FM",
        "frequency_khz": 103000
    }

    signal = publish_time_signals(
        audio, metadata, tmp_path / "signals"
    )

    job = STTBridge(
        tmp_path / "inbox"
    ).publish(audio, metadata)

    signal_data = json.loads(
        signal.read_text(encoding="utf-8")
    )
    job_data = json.loads(
        job.read_text(encoding="utf-8")
    )

    assert signal.parent.name == "signals"
    assert job.parent.name == "inbox"
    assert signal_data["job_id"] == job_data["job_id"]
    assert signal_data["bulletin_verified"] is False
    assert len(signal_data["matches"]) == 1


def test_preprocessor_failure_preserves_audio(tmp_path):
    audio = tmp_path / "invalid.wav"
    audio.write_bytes(b"invalid audio")

    result = publish_time_signals(
        audio, {}, tmp_path / "signals"
    )

    assert result is None
    assert audio.exists()


def test_signal_storage_failure_does_not_block_stt(tmp_path):
    audio = create_wav(tmp_path / "radio.wav")

    blocked = tmp_path / "signals"
    blocked.write_text("blocked")

    metadata = {"frequency_khz": 103000}

    result = publish_time_signals(
        audio, metadata, blocked
    )

    assert result is None

    job = STTBridge(
        tmp_path / "inbox"
    ).publish(audio, metadata)

    assert job.exists()
    assert audio.exists()


import pytest
from unittest.mock import Mock
from main import capture_device


@pytest.mark.parametrize("mode", ["signal", "silence", "failure"])
def test_capture_with_preprocessor(tmp_path, monkeypatch, mode):
    fm = Mock()
    gps = Mock()
    session = Mock()
    store = Mock()

    fm.get_data.return_value = {
        "events": [],
        "fm": {"frequency_khz": 103000},
        "rds": {"ps": "TEST FM"},
    }

    gps.get_data.return_value = {}

    monkeypatch.setattr(
        "main.check_capacity", lambda *args: None
    )

    def capture(output, seconds):
        if mode == "silence":
            return create_wav(output, pattern=())
        return create_wav(output)

    session.capture.side_effect = capture

    if mode == "failure":
        (tmp_path / "signals").write_text("blocked")

    context = ("fake-device", fm, gps, session, store)

    job = capture_device(context, 7, tmp_path)
    data = json.loads(job.read_text(encoding="utf-8"))

    assert job.exists()
    assert Path(data["audio_path"]).exists()

    signal = tmp_path / "signals" / job.name

    if mode == "signal":
        event = json.loads(signal.read_text(encoding="utf-8"))
        assert event["job_id"] == data["job_id"]
        assert event["bulletin_verified"] is False
    else:
        assert not signal.is_file()
