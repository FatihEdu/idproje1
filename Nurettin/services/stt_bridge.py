import json
import wave
import os
import tempfile
from pathlib import Path
from datetime import datetime, timezone


class STTBridge:
    def __init__(self, inbox="data/inbox"):
        self.inbox = Path(inbox)
        self.inbox.mkdir(parents=True, exist_ok=True)

    def publish(self, audio_path, metadata):
        audio_path = Path(audio_path).resolve()

        if not audio_path.is_file():
            raise FileNotFoundError(audio_path)

        with wave.open(str(audio_path), "rb") as wav:
            if wav.getnframes() <= 0:
                raise ValueError("Empty audio recording")

            audio_info = {
                "sample_rate": wav.getframerate(),
                "channels": wav.getnchannels(),
                "sample_width": wav.getsampwidth(),
                "duration_seconds": (
                    wav.getnframes() / wav.getframerate()
                ),
            }

        job = {
            "schema_version": 1,
            "job_id": audio_path.stem,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "audio_path": str(audio_path),
            "audio": audio_info,
            "metadata": metadata,
        }

        target = self.inbox / (
            audio_path.stem + ".json"
        )

        temporary = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.inbox,
                suffix=".tmp",
                delete=False,
            ) as temp:
                temporary = Path(temp.name)

                json.dump(
                    job, temp,
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )

                temp.flush()
                os.fsync(temp.fileno())

            temporary.replace(target)

        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

        return target
