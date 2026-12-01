import json
import subprocess
import time
import uuid
import threading

from config import (
    ADB_TIMEOUT,
    RESPONSE_TIMEOUT,
    POLL_INTERVAL,
)


class ADBService:
    def __init__(self, serial):
        self.serial = serial
        self.sequence = 0
        self.lock = threading.Lock()

    def run(self, *args, timeout=ADB_TIMEOUT):
        result = subprocess.run(
            ["adb", "-s", self.serial, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
            encoding="utf-8",
            errors="replace",
        )
        return result.stdout

    @staticmethod
    def parse_json(output, prefix):
        if prefix not in output:
            raise ValueError("JSON marker not found")

        raw = output.split(prefix, 1)[1].lstrip()
        data, _ = json.JSONDecoder().raw_decode(raw)

        if not isinstance(data, dict):
            raise ValueError("Invalid JSON object")

        return data

    def dump(self, service, prefix, timeout=ADB_TIMEOUT):
        output = self.run(
            "shell", "dumpsys", "activity",
            "service", service,
            timeout=timeout,
        )
        return self.parse_json(output, prefix)

    def request(self, service, prefix, action, *extras):
        with self.lock:
            self.sequence += 1
            sequence = self.sequence
            request_id = str(uuid.uuid4())

            self.run(
                "shell", "am", "startservice",
                "--user", "0",
                "-n", service,
                "--es", "action", action,
                "--es", "request_id", request_id,
                "--ei", "sequence", str(sequence),
                *extras,
            )

            deadline = time.monotonic() + RESPONSE_TIMEOUT

            while time.monotonic() < deadline:
                remaining = deadline - time.monotonic()

                try:
                    data = self.dump(
                        service, prefix,
                        timeout=remaining,
                    )
                except ValueError:
                    time.sleep(POLL_INTERVAL)
                    continue

                for response in data.get("responses", []):
                    if (
                        response.get("request_id") == request_id
                        and response.get("sequence") == sequence
                        and response.get("action") == action
                    ):
                        if response.get("ok") is True:
                            return data

                        raise RuntimeError(
                            f"Command failed: {action}"
                        )

                time.sleep(POLL_INTERVAL)

            raise TimeoutError(
                f"No response for action: {action}"
            )
