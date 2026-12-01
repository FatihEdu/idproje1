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
        return self.command("stop")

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
