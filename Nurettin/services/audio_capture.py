import wave
import tempfile
from pathlib import Path

from config import SAMPLE_RATE, CHANNELS, SAMPLE_WIDTH
from services.audio_stream import chunks

FRAME_SIZE = CHANNELS * SAMPLE_WIDTH


def record_wav(sock, session_id, token, output, frame_count):
    if type(frame_count) is not int or frame_count <= 0:
        raise ValueError("Invalid frame count")

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        dir=output.parent,
        suffix=".tmp",
        delete=False,
    ) as temp:
        temporary = Path(temp.name)

    remaining = frame_count

    try:
        with wave.open(str(temporary), "wb") as wav:
            wav.setnchannels(CHANNELS)
            wav.setsampwidth(SAMPLE_WIDTH)
            wav.setframerate(SAMPLE_RATE)

            stream = chunks(sock, session_id, token)

            while remaining > 0:
                first_frame, gap_frames, pcm = next(stream)

                if gap_frames != 0:
                    raise ValueError(
                        f"Audio gap: {gap_frames} frames"
                    )

                available = len(pcm) // FRAME_SIZE
                count = min(available, remaining)

                wav.writeframesraw(
                    pcm[:count * FRAME_SIZE]
                )

                remaining -= count

        temporary.replace(output)

    finally:
        temporary.unlink(missing_ok=True)

    return output
