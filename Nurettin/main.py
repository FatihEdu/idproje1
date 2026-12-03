import argparse
import logging
import wave
import uuid
from pathlib import Path

from config import (
    FREQUENCY_KHZ,
    SAMPLE_RATE,
    CHANNELS,
    SAMPLE_WIDTH,
)

from services.adb_service import ADBService
from services.fm_service import FMService
from services.gps_service import GPSService
from services.gps_validator import validate_gps
from services.stream_session import StreamSession
from services.rds_store import RDSStore
from services.stt_bridge import STTBridge
from services.time_signal import publish_time_signals
from services.runtime_guard import check_capacity, validate_frequency


def new_audio_path(base):
    folder = Path(base) / "audio"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{uuid.uuid4().hex}.wav"


def run_demo(seconds=1, base="data"):
    if type(seconds) is not int or not 1 <= seconds <= 300:
        raise ValueError("Duration must be 1-300 seconds")

    output = new_audio_path(base)

    with wave.open(str(output), "wb") as wav:
        wav.setnchannels(CHANNELS)
        wav.setsampwidth(SAMPLE_WIDTH)
        wav.setframerate(SAMPLE_RATE)

        silence = bytes(
            SAMPLE_RATE * CHANNELS * SAMPLE_WIDTH
        )

        for _ in range(seconds):
            wav.writeframesraw(silence)

    metadata = {
        "demo": True,
        "frequency_khz": FREQUENCY_KHZ,
        "station": "DEMO FM",
        "gps": validate_gps({}),
    }

    return STTBridge(
        Path(base) / "inbox"
    ).publish(output, metadata)


def save_rds(store, serial, snapshot, fm):
    events = snapshot.get("events")

    if not isinstance(events, list) or len(events) > 128:
        raise ValueError("Invalid RDS event page")

    if not events:
        return 0

    previous_seq = 0
    event_ids = set()

    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Invalid RDS event")

        seq = event.get("seq")
        event_id = event.get("event_id")

        if type(seq) is not int or not previous_seq < seq <= 2**63 - 1:
            raise ValueError("Invalid RDS sequence")

        if not isinstance(event_id, str) or not event_id:
            raise ValueError("Invalid RDS event ID")

        if event_id in event_ids:
            raise ValueError("Duplicate event ID in page")

        event_ids.add(event_id)
        previous_seq = seq

    inserted = store.save_events(serial, events)

    # ACK only after successful database commit.
    fm.ack(previous_seq)

    return inserted


def verify_fm_state(snapshot, frequency):
    if not isinstance(snapshot, dict):
        raise ValueError("Invalid FM snapshot")

    radio = snapshot.get("fm")

    if not isinstance(radio, dict):
        raise ValueError("Missing FM state")

    if snapshot.get("status_error") is not None or radio.get("status_error"):
        raise RuntimeError("FM status readback failed")

    if radio.get("on") is not True:
        raise RuntimeError("FM radio is not on")

    actual = radio.get("frequency_khz")

    if type(actual) is not int or actual != frequency:
        raise RuntimeError("FM frequency mismatch")

    if radio.get("rds_enabled") is not True:
        raise RuntimeError("RDS is not enabled")

    if radio.get("rds_listener_registered") is not True:
        raise RuntimeError("RDS listener is not registered")

    return radio


def prepare_device(serial, base="data", frequency=FREQUENCY_KHZ):
    validate_frequency(frequency)
    adb = ADBService(serial)
    fm = FMService(adb)
    gps = GPSService(adb)
    session = StreamSession(fm)

    store = RDSStore(Path(base) / "rds.db")

    safe_to_cleanup = False
    gps_started = False
    stage = "fm_start"

    try:
        fm.start()

        stage = "stream_state"
        session.wait_state("STOPPED", allow_idle=True)
        safe_to_cleanup = True

        stage = "fm_tune"
        fm.tune(frequency)

        stage = "rds_enable"
        fm.rds_on()

        stage = "fm_readback"
        verify_fm_state(fm.status(), frequency)

        stage = "gps_start"
        gps.start()
        gps_started = True

        stage = "gps_configure"
        gps.configure(1000)

    except (Exception, KeyboardInterrupt):
        logging.error(
            "Device initialization failed at: %s",
            stage,
        )

        if safe_to_cleanup:
            try:
                session.wait_state("STOPPED", allow_idle=True)

                try:
                    if gps_started:
                        gps.stop()
                finally:
                    fm.stop()

            except Exception as exc:
                logging.error(
                    "Startup cleanup unconfirmed: %s",
                    type(exc).__name__,
                )

        if not safe_to_cleanup or stage == "gps_start":
            logging.error("Manual device inspection required")

        raise

    return serial, fm, gps, session, store


def capture_device(context, seconds=60, base="data"):
    if type(seconds) is not int or not 1 <= seconds <= 300:
        raise ValueError("Duration must be 1-300 seconds")

    check_capacity(base, seconds)

    serial, fm, gps, session, store = context

    before = fm.get_data()
    save_rds(store, serial, before, fm)

    output = new_audio_path(base)

    session.capture(output, seconds)

    after = fm.get_data()
    save_rds(store, serial, after, fm)

    try:
        gps_data = validate_gps(gps.get_data())
    except ValueError:
        gps_data = validate_gps({})

    radio = after.get("fm", {})
    rds = after.get("rds", {})

    metadata = {
        "demo": False,
        "metadata_timing": "after_capture",
        "frequency_khz": radio.get("frequency_khz"),
        "rssi_raw": radio.get("rssi_raw"),
        "snr_raw": radio.get("snr_raw"),
        "station": rds.get("ps"),
        "radio_text": rds.get("rt"),
        "pi": rds.get("pi"),
        "ecc": rds.get("ecc"),
        "rds_receiving": rds.get("receiving"),
        "rds_content_age_ms": rds.get("content_age_ms"),
        "gps": gps_data,
    }

    publish_time_signals(
        output, metadata, Path(base) / "signals"
    )

    return STTBridge(
        Path(base) / "inbox"
    ).publish(output, metadata)


def run_device(serial, seconds=60, base="data", frequency=FREQUENCY_KHZ):
    if type(seconds) is not int or not 1 <= seconds <= 300:
        raise ValueError("Duration must be 1-300 seconds")

    context = prepare_device(serial, base, frequency)
    try:
        result = capture_device(context, seconds, base)
    except (Exception, KeyboardInterrupt):
        cleanup_after_error(context)
        raise

    shutdown_device(context)
    return result


def shutdown_device(context):
    _, fm, gps, session, _ = context

    session.wait_state("STOPPED", allow_idle=True)
    try:
        gps.stop()
    finally:
        fm.stop()


def cleanup_after_error(context):
    try:
        shutdown_device(context)
    except Exception as exc:
        logging.error(
            "Cleanup unconfirmed: %s. Manual recovery required.",
            type(exc).__name__,
        )


def main():
    parser = argparse.ArgumentParser(
        description="FM Weather Pi Service"
    )

    mode = parser.add_mutually_exclusive_group(
        required=True
    )

    mode.add_argument(
        "--demo", action="store_true"
    )
    mode.add_argument("--serial")

    parser.add_argument(
        "--seconds", type=int, default=10
    )

    parser.add_argument("--frequency-khz", type=int, default=FREQUENCY_KHZ)
    args = parser.parse_args()

    print("FM Weather Pi Service starting...")

    if args.demo:
        print("Mode: DEMO - No hardware")
        result = run_demo(args.seconds)
    else:
        print("Mode: Android device")
        result = run_device(
            args.serial, args.seconds, frequency=args.frequency_khz
        )

    print("Audio capture completed")
    print("STT job prepared:", result)


if __name__ == "__main__":
    main()
