# FM Weather Raspberry Pi Service

Interdisciplinary Design Project
Istanbul Atlas University - Team 17

## Features

- Android FM and GPS control via USB/ADB
- FMP1 digital PCM audio reception
- FM status and GPS validation
- RDS SQLite persistence and ACK
- WAV recording and STT JSON job generation
- Independent FM/GPS telemetry
- Raw SNR and RSSI monitoring
- SNR quality classification
- Persistent native WebSocket transport
- Automatic reconnect with exponential backoff
- Atomic local telemetry storage
- Device shutdown verification
- Linux systemd deployment
- Hardware-independent demo mode

## Architecture

Android FM/GPS Bridge
    -> Raspberry Pi Control Service
    -> WAV + JSON -> STT/LLM

Independent telemetry:
    -> WebSocket -> Backend -> Dashboard

## Windows Setup

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

## Demo

python main.py --demo --seconds 10

## Tests

python -m pytest -q

## Telemetry Configuration

Set TELEMETRY_URL to the agreed backend
ws:// or wss:// endpoint.

Target sampling interval: 2 seconds.
Actual timing depends on ADB and network latency.

Local output: data/telemetry/latest.json

See TELEMETRY.md for the JSON contract.

Delivery is best-effort without historical replay.
Missing measurements remain null.
SNR and RSSI are raw hardware values.

## Raspberry Pi Deployment

Use Raspberry Pi OS and Python venv.
Docker is not required.

sudo bash install.sh

Configure /opt/fm-weather/.env before startup.
Verify USB permissions and ADB authorization.

The installer does not start the service automatically.
Automatic service restart is disabled for safety.

## Verification - 2026-12-03

- Windows: 182/182 tests passed.
- Ubuntu WSL: 182/182 tests passed.
- Transient systemd test: 182/182 passed.
- Adapted systemd configuration: PASS.
- Python dependency check: PASS.
- Bash installer syntax: PASS.
- Local HTTP delivery: PASS.
- Local WebSocket and reconnect tests: PASS.
- Simulated device shutdown tests: PASS.

Peak memory during systemd test: 36.5 MB.
This is not a physical Pi runtime measurement.

## Pending Integration

- Physical Raspberry Pi and Android verification
- Actual backend WebSocket endpoint and authentication
- STT/LLM consumer integration
- End-to-end dashboard verification
- Physical device reboot and shutdown acceptance

Recording sessions are not gapless.
Advanced recording and frequency selection are optional.

## Developer

Nurettin Erdogan


## Integration Verification - 2026-12-03

- Izzet FastAPI backend: 14 automated tests passed.
- Native WebSocket delivery and SQLite storage: PASS.
- Live FM/GPS dashboard WebSocket delivery: PASS.
- Real backend interruption and reconnect: PASS.
- SQLite persistence after restart: PASS.
- Ahmet offline Turkish STT integration: PASS.
- Automatic WAV/JSON queue processing: PASS.
- STT result delivery to backend: PASS.
- Queue capacity pause and resume tests: PASS.

Tests used simulated FM/GPS measurements and synthetic
speech. Physical Raspberry Pi performance and real FM
recognition accuracy remain unverified.

## Shared Deployment Configuration

Nurettin:
- TELEMETRY_URL=ws://127.0.0.1:5000/ws/telemetry
- STT inbox: /opt/fm-weather/data/inbox
- WAV files: /opt/fm-weather/data/audio

Ahmet:
- FM_WATCH_DIR=/opt/fm-weather/data/inbox
- BACKEND_API_URL=http://127.0.0.1:5000/api/telemetri
- Configure FM_OUTPUT_JSONL to a writable path.
- Install FFmpeg and cache the STT model before offline use.
- Adapt service paths and user to the actual Pi 400.

Agree on shared directory permissions so the STT worker
can read and remove processed WAV and JSON files.

Metadata aliases: rds_ps, frekans, timestamp.
Timestamp represents host job creation time, not
authoritative GNSS UTC.

When storage capacity is insufficient or the STT queue
is full, capture pauses while telemetry continues.
Capture resumes when capacity becomes available.

Backend authentication is optional and must be coordinated.
