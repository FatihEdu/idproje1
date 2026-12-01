# FM Weather Pi Service

## Project Description

Raspberry Pi control service for the FM Weather interdisciplinary
design project at Istanbul Atlas University.

The service connects the Android FM receiver to the speech
recognition and weather information extraction pipeline.

## Features

- Android communication through ADB
- FM receiver control
- RDS event storage using SQLite
- GPS data validation
- TCP PCM audio reception
- Audio session management
- WAV file generation
- JSON metadata generation
- Local STT input directory
- Repeated capture service
- Linux systemd configuration
- Hardware-independent demo mode

## Architecture

Android FM Application
        |
        | ADB / TCP
        v
Raspberry Pi Control Service
        |
        | WAV + JSON
        v
STT / LLM Pipeline
        |
        v
Backend / SQLite
        |
        v
Web Dashboard

## Requirements

- Python 3.12 (development environment)
- Android Debug Bridge (ADB)
- Raspberry Pi OS or compatible Linux for deployment
- Android device with FM Weather bridge application

## Windows Development

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

## Demo Mode

python main.py --demo --seconds 10

Demo mode generates silent test audio and JSON metadata.
No Android device is required.

## Android Device Mode

adb devices -l

python main.py --serial DEVICE_SERIAL --seconds 60

## Repeated Capture Service

python service_runner.py --serial DEVICE_SERIAL --seconds 60 --pause 2

This mode stops on errors instead of automatically restarting
an unconfirmed audio session.

Recording intervals are not gapless.

## Audio Format

- PCM_S16LE
- Sample rate: 44100 Hz
- Channels: 2
- Sample width: 16 bits

## Output Directories

- data/audio/: WAV recordings
- data/inbox/: STT job JSON files
- data/rds.db: RDS event database

## Tests

python -m pytest -v

Windows (Python 3.12.10): 82 tests passed.
Ubuntu WSL (Python 3.14.4): 82 tests passed.

## Linux Deployment

The fm-weather.service file provides a systemd configuration.

Before deployment:

- Install Python and ADB.
- Create the fmweather service user.
- Configure USB permissions and ADB authorization.
- Install the project under /opt/fm-weather.
- Create the Linux virtual environment.
- Configure ADB_SERIAL in the .env file.
- Verify the service with the actual Android device.

Automatic restart is disabled for safety.

## Integration Status

Implemented:
- Control modules
- TCP audio parsing
- WAV and JSON generation
- Local RDS persistence
- Service loop
- Automated software tests

Pending:
- Physical Android and Raspberry Pi verification
- Final STT input contract
- RDS journal ACK integration
- Storage capacity management
- Gapless recording and bulletin segmentation
- Real systemd deployment test

## Developer

Nurettin Erdogan

Interdisciplinary Design Project
Istanbul Atlas University
2026


## Automated Linux Installation

sudo bash install.sh

The installer prepares the Python environment,
runs automated tests and installs the systemd unit.

The service is not started automatically.

## Integration Simulation

The test suite includes simulated Android ADB
responses and real local TCP socket communication.

Automatic RDS ACK remains disabled until the
actual event sequence schema is verified.

Physical Raspberry Pi deployment and the final
STT interface are pending verification.


## Cross-Platform Verification

- Windows: PASS (82/82 tests)
- Ubuntu WSL 2: PASS (82/82 tests)
- Bash installer syntax: PASS
- Android integration simulation: PASS
- Physical Raspberry Pi verification: Pending
- Actual Android integration: Pending
- Final STT integration: Pending


## Final Prototype Verification

- Windows Python 3.12: 82/82 tests passed.
- Ubuntu WSL Python 3.14: 82/82 tests passed.
- Transient systemd test execution: 82/82 passed.
- Adapted systemd configuration verification: PASS.
- Turkish synthetic speech WAV publishing: PASS.
- Startup and shutdown error handling: Tested.

## Pending Hardware Integration

- Physical Raspberry Pi deployment.
- Actual Android ADB and TCP communication.
- Android USB permissions.
- RDS event acknowledgement verification.
- STT/LLM consumer integration.
- Gapless audio recording.

The current service uses segmented recording sessions
with pauses between recordings. It does not yet
provide gapless audio capture.
