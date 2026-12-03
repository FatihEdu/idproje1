from config import GPS_SERVICE, GPS_JSON_PREFIX


class GPSService:
    def __init__(self, adb):
        self.adb = adb

    def command(self, action, *extras):
        return self.adb.request(
            GPS_SERVICE,
            GPS_JSON_PREFIX,
            action,
            *extras,
        )

    def start(self):
        return self.command("start")

    def status(self):
        return self.command("status")

    def configure(self, interval_ms=1000):
        if not isinstance(interval_ms, int):
            raise ValueError("Interval must be an integer")

        if not 1000 <= interval_ms <= 3600000:
            raise ValueError("Invalid GPS interval")

        return self.command(
            "configure",
            "--el",
            "interval_ms",
            str(interval_ms),
        )

    def get_data(self):
        return self.adb.dump(
            GPS_SERVICE,
            GPS_JSON_PREFIX,
        )


    def stop(self):
        from services.adb_service import ADBService

        try:
            self.command("stop")
        except TimeoutError:
            # GPS service may disappear after stop.
            pass

        output = self.adb.run(
            "shell", "dumpsys", "activity",
            "service", GPS_SERVICE,
        )

        if GPS_JSON_PREFIX not in output:
            for line in output.splitlines():
                if line.strip().lower().startswith(
                    "no services match"
                ):
                    return True

            raise RuntimeError(
                "GPS shutdown could not be confirmed"
            )

        data = ADBService.parse_json(
            output, GPS_JSON_PREFIX
        )

        if (data.get("running") is not False
                or data.get("wake_lock_held") is not False):
            raise RuntimeError(
                "GPS shutdown could not be confirmed"
            )

        return True
