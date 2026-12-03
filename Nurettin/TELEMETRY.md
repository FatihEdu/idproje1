# FM Weather Telemetry API - v1

## Data flow

Android FM/GPS -> Raspberry Pi -> Backend API -> Dashboard

Telemetry is independent of STT and LLM.
Target sampling interval: 2 seconds.

## API

Backend endpoint: ws://127.0.0.1:5000/ws/telemetry
Native WebSocket, one JSON text message per sample, no required application ACK.
Persistent connection, ping/pong keepalive, reconnect backoff 2–30 seconds.
HTTP POST remains available only when an http:// or https:// URL is configured.

Configure the actual endpoint using TELEMETRY_URL.

## Example payload

```json
{
  "schema_version": 1,
  "sample_id": "example-sample",
  "observed_at_host_utc": "2026-12-03T11:00:00+00:00",
  "fm": {
    "valid": true,
    "frequency_khz": 103000,
    "snr_raw": 23,
    "rssi_raw": -78,
    "snr_quality": "good",
    "status_age_ms": 100,
    "rds_state": "RECEIVING",
    "rds": {
      "ps": "TEST FM",
      "rt": "Hava durumu",
      "pi": 123,
      "ecc": null
    }
  },
  "gps": {
    "position_valid": false,
    "latitude": null,
    "longitude": null,
    "accuracy_m": null,
    "fix_age_ms": null,
    "time_estimated_utc": "2026-12-03T11:00:00Z",
    "time_quality": "NMEA_TIME_UNVERIFIED",
    "time_estimate_usable": true,
    "time_source": "NMEA_MONOTONIC",
    "time_anchor_origin": null,
    "time_is_authoritative_utc": false,
    "time_accuracy_bound_ms": null,
    "time_last_verified_sync_age_ms": null
  },
  "errors": {}
}
```

## SNR classification

- SNR < 15: bad
- 15 <= SNR < 20: medium
- SNR >= 20: good
- Missing SNR: null

SNR and RSSI are raw hardware values, not dB/dBm.
Missing values must not be converted to zero.
GPS time is an estimate, not authoritative UTC.

## Dashboard

Display live SNR history, frequency, RSSI, RDS,
GPS position, accuracy and time quality.

Display missing or stale measurements as unknown.

## Local storage

data/telemetry/latest.json

## Status

- Automated tests: 192 passed on Windows and Ubuntu WSL.
- Simulated telemetry JSON: PASS.
- Local HTTP delivery test: PASS.
- Physical device integration: pending.
- Izzet backend integration: PASS on Windows.

Delivery is best-effort, without a persistent retry queue. During outages only the latest local JSON is retained; no historical replay. WebSocket transport does not prove backend persistence. Use wss:// for untrusted networks; confirm protocol, endpoint and authentication with backend owner.
