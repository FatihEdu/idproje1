import math

from config import FM_SERVICE, FM_JSON_PREFIX, FREQUENCY_KHZ


class FMService:
    def __init__(self, adb):
        self.adb = adb

    def command(self, action, *extras):
        return self.adb.request(
            FM_SERVICE,
            FM_JSON_PREFIX,
            action,
            *extras,
        )

    def start(self):
        return self.command("start")

    def stop(self):
        self.command("stop")
        # An ACK alone does not prove the tuner and wake lock are off.
        snapshot = self.status()
        if not isinstance(snapshot, dict):
            raise RuntimeError("FM shutdown could not be confirmed")
        radio = snapshot.get("fm")
        service = snapshot.get("service")
        audio = snapshot.get("digital_audio")
        age = snapshot.get("status_age_ms")
        if not (
            isinstance(radio, dict)
            and isinstance(service, dict)
            and isinstance(audio, dict)
            and snapshot.get("status_error") is None
            and type(age) in (int, float)
            and 0 <= age <= 3000
            and math.isfinite(age)
            and radio.get("on") is False
            and service.get("desired_running") is False
            and service.get("wake_lock_held") is False
        ):
            raise RuntimeError("FM shutdown could not be confirmed")
        stopped = (
            audio.get("state") == "STOPPED"
            and audio.get("cleanup_unconfirmed") is False
        )
        idle = (
            audio.get("state") == "IDLE"
            and "mode" in audio and audio["mode"] is None
            and audio.get("session_id") in (None, "")
            and ("cleanup_unconfirmed" not in audio
                 or audio["cleanup_unconfirmed"] is False)
        )
        if not (stopped or idle):
            raise RuntimeError("FM digital shutdown could not be confirmed")
        return snapshot

    def ping(self):
        return self.command("ping")

    def status(self):
        return self.command("status")

    def tune(self, frequency=FREQUENCY_KHZ):
        if not isinstance(frequency, int):
            raise ValueError("Frequency must be an integer")

        if not 87500 <= frequency <= 108000:
            raise ValueError("Invalid FM frequency")

        if frequency % 50 != 0:
            raise ValueError("Frequency step must be 50 kHz")

        return self.command(
            "tune",
            "--el",
            "frequency_khz",
            str(frequency),
        )

    def rds_on(self):
        return self.command("rds_on")

    def rds_off(self):
        return self.command("rds_off")

    def listen(self):
        return self.command("listen")

    def get_data(self, timeout=15):
        return self.adb.dump(
            FM_SERVICE,
            FM_JSON_PREFIX,
            timeout=timeout,
        )

    def stream_start(self):
        return self.command("audio_stream_start")

    def stream_stop(self):
        return self.command("audio_stream_stop")

    def digital_stop(self):
        return self.command("audio_digital_stop")

    def ack(self, ack_seq):
        if type(ack_seq) is not int or ack_seq < 0:
            raise ValueError("Invalid RDS ACK sequence")

        return self.command(
            "ack",
            "--el",
            "ack_seq",
            str(ack_seq),
        )
