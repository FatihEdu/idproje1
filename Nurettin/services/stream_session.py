import time
import re

from config import SAMPLE_RATE
from services.audio_stream import connect_stream
from services.audio_capture import record_wav


class StreamSession:
    def __init__(self, fm):
        self.fm = fm
        self.adb = fm.adb

    def wait_state(self, state, timeout=12, *, allow_idle=False):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            data = self.fm.get_data(timeout=remaining)
            audio = data.get("digital_audio", {})

            # FM Bridge 7r8 omits cleanup_unconfirmed in a never-started IDLE state.
            if (
                allow_idle and state == "STOPPED"
                and audio.get("state") == "IDLE"
                and "mode" in audio and audio["mode"] is None
                and audio.get("session_id") in (None, "")
                and ("cleanup_unconfirmed" not in audio
                     or audio["cleanup_unconfirmed"] is False)
            ):
                return audio

            if audio.get("state") == state:
                if state == "RUNNING":
                    if audio.get("mode") == "stream":
                        return audio

                elif state == "STOPPED":
                    if audio.get("cleanup_unconfirmed") is False:
                        return audio

            time.sleep(0.25)

        raise TimeoutError(
            f"Audio state not confirmed: {state}"
        )

    def capture(self, output, seconds=60):
        if type(seconds) is not int or seconds <= 0:
            raise ValueError("Invalid recording duration")

        host_port = None

        # Verify that no previous stream is active (including initial IDLE).
        self.wait_state("STOPPED", allow_idle=True)

        try:
            self.fm.stream_start()
        except Exception as exc:
            raise RuntimeError(
                "Stream start unconfirmed. "
                "Manual recovery required."
            ) from exc

        try:
            audio = self.wait_state("RUNNING")

            phone_port = audio.get("port")
            session_id = audio.get("session_id")
            token = audio.get("token")

            if type(phone_port) is not int or not 1 <= phone_port <= 65535:
                raise ValueError("Invalid phone port")

            if not isinstance(session_id, str) or not session_id:
                raise ValueError("Invalid session ID")

            if not isinstance(token, str) or not re.fullmatch(
                r"[0-9a-f]{32}", token
            ):
                raise ValueError("Invalid stream token")

            expected_format = {
                "sample_rate": 44100,
                "channels": 2,
                "bits_per_sample": 16,
                "encoding": "PCM_S16LE",
                "source": 9,
            }

            for field, expected in expected_format.items():
                actual = audio.get(field)

                if type(actual) is not type(expected) or actual != expected:
                    raise ValueError(f"Invalid audio format: {field}")

            result = self.adb.run(
                "forward",
                "tcp:0",
                f"tcp:{phone_port}",
            )

            host_port = int(result.strip())

            with connect_stream(host_port) as sock:
                return record_wav(
                    sock,
                    session_id,
                    token,
                    output,
                    seconds * SAMPLE_RATE,
                )

        finally:
            try:
                self.fm.stream_stop()
                self.wait_state("STOPPED")

            except Exception as exc:
                raise RuntimeError(
                    "Stream cleanup unconfirmed. "
                    f"Host port: {host_port}. "
                    "Do not restart automatically."
                ) from exc

            if host_port is not None:
                self.adb.run(
                    "forward",
                    "--remove",
                    f"tcp:{host_port}",
                )
