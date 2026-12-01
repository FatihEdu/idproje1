import json
import wave
import pytest
from pathlib import Path

from main import run_demo
from services.stt_bridge import STTBridge


def test_demo_pipeline(tmp_path):
    result = run_demo(1, tmp_path)

    assert result.exists()

    job = json.loads(
        result.read_text(encoding="utf-8")
    )

    assert job["schema_version"] == 1
    assert job["metadata"]["demo"] is True
    assert job["metadata"]["frequency_khz"] == 103000
    assert job["audio"]["duration_seconds"] == 1.0

    audio = Path(job["audio_path"])

    assert audio.exists()

    with wave.open(str(audio), "rb") as wav:
        assert wav.getframerate() == 44100
        assert wav.getnchannels() == 2
        assert wav.getnframes() == 44100


def test_unique_job_ids(tmp_path):
    first = run_demo(1, tmp_path)
    second = run_demo(1, tmp_path)

    assert first != second


def test_invalid_demo_duration(tmp_path):
    with pytest.raises(ValueError):
        run_demo(0, tmp_path)


def test_missing_audio(tmp_path):
    bridge = STTBridge(tmp_path / "inbox")

    with pytest.raises(FileNotFoundError):
        bridge.publish(
            tmp_path / "missing.wav", {}
        )


def test_empty_audio(tmp_path):
    audio = tmp_path / "empty.wav"

    with wave.open(str(audio), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(44100)

    bridge = STTBridge(tmp_path / "inbox")

    with pytest.raises(ValueError):
        bridge.publish(audio, {})


def test_no_temporary_files(tmp_path):
    run_demo(1, tmp_path)

    assert not list(tmp_path.rglob("*.tmp"))
