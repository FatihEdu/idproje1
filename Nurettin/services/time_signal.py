import json
import wave
import logging
import os
import tempfile

from pathlib import Path
from datetime import datetime, timezone
from services.tone_detector import TimeSignalDetector


def scan_recording(audio_path):
    detector = TimeSignalDetector()
    matches = []
    frame = 0

    with wave.open(str(audio_path), "rb") as wav:
        if (
            wav.getframerate(),
            wav.getnchannels(),
            wav.getsampwidth()
        ) != (44100, 2, 2):
            raise ValueError("Unsupported PCM format")

        while True:
            pcm = wav.readframes(2048)
            if not pcm:
                break

            matches.extend(detector.feed(frame, pcm))
            frame += len(pcm) // 4

    return matches


def publish_time_signals(audio_path, metadata, folder):
    temporary = None

    try:
        audio_path = Path(audio_path)
        matches = scan_recording(audio_path)

        if not matches:
            return None

        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)

        payload = {
            "schema_version": 1,
            "event_type": "time_signal",
            "job_id": audio_path.stem,
            "detected_at_host_utc":
                datetime.now(timezone.utc).isoformat(),
            "frequency_khz": metadata.get("frequency_khz"),
            "station": metadata.get("station"),
            "detector": "Fatih TimeSignalDetector",
            "frame_reference": "wav_relative",
            "sample_rate": 44100,
            "bulletin_verified": False,
            "matches": matches,
        }

        target = folder / (audio_path.stem + ".json")

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=folder,
            suffix=".tmp",
            delete=False,
        ) as f:
            temporary = Path(f.name)
            json.dump(payload, f, ensure_ascii=False,
                      indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())

        temporary.replace(target)

        logging.info("Time signal published: %s", target)
        return target

    except Exception as exc:
        logging.warning(
            "Preprocessor failed; audio delivery continues: %s",
            type(exc).__name__
        )
        return None

    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                logging.warning("Signal temp cleanup failed")
