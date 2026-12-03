"""Live FM/GPS telemetry independent of speech processing."""
import json
import logging
import math
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from services.gps_validator import validate_gps
from services.telemetry_ws import WebSocketPublisher


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def snr_quality(snr):
    snr = number(snr)
    if snr is None:
        return None
    return "bad" if snr < 15 else "medium" if snr < 20 else "good"


def fm_fields(snapshot):
    fm = snapshot.get("fm") or {}
    age = number(snapshot.get("status_age_ms"))
    frequency = fm.get("frequency_khz")
    valid = (snapshot.get("status_error") is None and age is not None
             and 0 <= age <= 3000 and fm.get("on") is True
             and type(frequency) is int and 87500 <= frequency <= 108000)
    snr = number(fm.get("snr_raw")) if valid else None
    rssi = number(fm.get("rssi_raw")) if valid else None
    rds = snapshot.get("rds") or {}
    state = fm.get("rds_reception_state") if valid else None
    # A fresh callback does not make every cached RDS field fresh.
    # 60 seconds is a conservative dashboard policy, not an RF guarantee.
    rds_valid = (state == "RECEIVING" and rds.get("receiving") is True
                 and rds.get("frequency_khz") == frequency)
    def rds_value(key):
        field_age = number(rds.get(key + "_age_ms"))
        if not rds_valid or field_age is None or not 0 <= field_age <= 60000:
            return None
        value = rds.get(key)
        if key in ("ps", "rt"):
            return value if isinstance(value, str) and value.strip() else None
        return value if type(value) is int else None

    return {"valid": valid, "frequency_khz": frequency if valid else None,
            "snr_raw": snr, "rssi_raw": rssi, "snr_quality": snr_quality(snr),
            "status_age_ms": age, "rds_state": state,
            "rds": {k: rds_value(k) for k in ("ps", "rt", "pi", "ecc")}}


def gps_fields(snapshot):
    session = snapshot.get("session_id")
    if not isinstance(session, str) or not session.strip():
        snapshot = {}
    position = snapshot.get("position") or {}
    # Require the GPS provider, even when running with an older validator.
    data = validate_gps(snapshot)
    if position.get("source") != "GPS_PROVIDER":
        data.update(position_valid=False, latitude=None, longitude=None,
                    accuracy_m=None, fix_age_ms=None)
    quality = snapshot.get("time_quality")
    if quality not in ("GNSS_FIX_TIME", "NMEA_TIME_UNVERIFIED", "HOLDOVER"):
        quality = "UNAVAILABLE"
    source = snapshot.get("time_source")
    if source not in ("GPS_MONOTONIC", "NMEA_MONOTONIC"):
        source = "UNAVAILABLE"
    stamp = data.get("time_estimated_utc")
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        timestamp_ok = parsed.utcoffset() is not None
    except (AttributeError, TypeError, ValueError, OverflowError):
        timestamp_ok = False
    usable = (snapshot.get("running") is True
              and snapshot.get("time_estimate_usable") is True
              and quality != "UNAVAILABLE" and source != "UNAVAILABLE"
              and timestamp_ok)
    data.update(time_estimate_usable=usable,
                time_estimated_utc=stamp if usable else None,
                time_quality=quality, time_source=source,
                time_anchor_origin=snapshot.get("time_anchor_origin") if usable else None,
                time_is_authoritative_utc=False,
                time_accuracy_bound_ms=None,
                time_last_verified_sync_age_ms=None)
    return data


def collect(fm, gps):
    errors = {}
    try:
        radio = fm_fields(fm.status())
    except Exception as exc:
        radio = fm_fields({})
        errors["fm"] = type(exc).__name__
    try:
        location = gps_fields(gps.get_data())
    except Exception as exc:
        location = gps_fields({})
        errors["gps"] = type(exc).__name__
    return {"schema_version": 1, "sample_id": uuid4().hex,
            "observed_at_host_utc": datetime.now(timezone.utc).isoformat(),
            "fm": radio, "gps": location, "errors": errors}


def publish_latest(sample, base="data"):
    folder = Path(base) / "telemetry"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "latest.json"
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder,
                                         suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            json.dump(sample, f, ensure_ascii=False, allow_nan=False)
        tmp.replace(target)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return target


def post_sample(sample, url):
    request = Request(url, data=json.dumps(sample, allow_nan=False).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=2) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError("Telemetry HTTP failure")


def run_telemetry(fm, gps, stop, base="data", interval=2, url=None):
    if interval < 1:
        raise ValueError("Telemetry interval must be at least one second")
    url = url or os.environ.get("TELEMETRY_URL")
    publisher = WebSocketPublisher(url) if url and url.startswith(("ws://", "wss://")) else None
    last_warning = -float("inf")
    try:
        while not stop.is_set():
            started = time.monotonic()
            sample = collect(fm, gps)
            try:
                publish_latest(sample, base)
            except Exception as exc:
                if started - last_warning >= 30:
                    logging.warning("Telemetry local storage failed: %s", type(exc).__name__)
                    last_warning = started
            try:
                if url and not stop.is_set():
                    if publisher is not None:
                        publisher.send(sample)
                    else:
                        post_sample(sample, url)
            except Exception as exc:
                if started - last_warning >= 30:
                    logging.warning("Telemetry delivery failed: %s", type(exc).__name__)
                    last_warning = started
            stop.wait(max(0, interval - (time.monotonic() - started)))
    finally:
        if publisher is not None:
            publisher.close()


@contextmanager
def telemetry_monitor(fm, gps, base="data"):
    stop = threading.Event()
    worker = threading.Thread(target=run_telemetry, args=(fm, gps, stop, base),
                              name="fm-gps-telemetry")
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join()
