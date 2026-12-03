import shutil
from pathlib import Path

from config import SAMPLE_RATE, CHANNELS, SAMPLE_WIDTH

MIN_FREE_BYTES = 256 * 1024 * 1024
MAX_PENDING_JOBS = 100


class CapacityError(RuntimeError):
    pass


def check_capacity(base, seconds):
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)

    required = (
        SAMPLE_RATE * CHANNELS
        * SAMPLE_WIDTH * seconds + 44
    )

    free = shutil.disk_usage(base).free

    if free < MIN_FREE_BYTES + required:
        raise CapacityError("Insufficient disk space")

    inbox = base / "inbox"
    pending = sum(1 for _ in inbox.glob("*.json"))

    if pending >= MAX_PENDING_JOBS:
        raise CapacityError("STT job queue is full")


def validate_frequency(frequency):
    if type(frequency) is not int:
        raise ValueError("Frequency must be an integer")

    if not 87500 <= frequency <= 108000:
        raise ValueError("Frequency out of range")

    if frequency % 50 != 0:
        raise ValueError("Invalid frequency step")

    return frequency
