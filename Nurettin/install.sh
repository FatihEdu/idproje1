#!/usr/bin/env bash

set -euo pipefail

APP_DIR="/opt/fm-weather"
SERVICE_USER="fmweather"
SERVICE_FILE="/etc/systemd/system/fm-weather.service"

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SOURCE_DIR"

if [ "$(id -u)" -ne 0 ]; then
    echo "Run with: sudo bash install.sh"
    exit 1
fi

if [ -e "$APP_DIR" ] || [ -e "$SERVICE_FILE" ]; then
    echo "Existing installation detected. Aborting."
    exit 1
fi

echo "[1/7] Installing dependencies..."

apt-get update
apt-get install -y python3 python3-venv adb

echo "[2/7] Creating service user..."

if ! id "$SERVICE_USER" >/dev/null 2>&1; then
    useradd --system --create-home \
        --shell /usr/sbin/nologin "$SERVICE_USER"
fi

echo "[3/7] Copying project files..."

mkdir -p "$APP_DIR"/{services,tests,data,logs}

install -m 644 \
    main.py service_runner.py config.py \
    requirements.txt README.md TELEMETRY.md .env.example \
    "$APP_DIR/"

install -m 644 services/*.py "$APP_DIR/services/"
install -m 644 tests/*.py "$APP_DIR/tests/"

cp .env.example "$APP_DIR/.env"

chown -R "$SERVICE_USER:$SERVICE_USER" "$APP_DIR"
chmod 600 "$APP_DIR/.env"

echo "[4/7] Creating Python environment..."

runuser -u "$SERVICE_USER" -- \
    python3 -m venv "$APP_DIR/.venv"

runuser -u "$SERVICE_USER" -- \
    "$APP_DIR/.venv/bin/python" -m pip install \
    -r "$APP_DIR/requirements.txt"

echo "[5/7] Running automated tests..."

cd "$APP_DIR"

runuser -u "$SERVICE_USER" -- \
    "$APP_DIR/.venv/bin/python" -m pytest -q

echo "[6/7] Installing systemd service..."

install -m 644 \
    "$SOURCE_DIR/fm-weather.service" \
    "$SERVICE_FILE"

systemctl daemon-reload
systemd-analyze verify "$SERVICE_FILE"

echo "[7/7] Installation completed."

echo "Configure Android USB permissions and ADB authorization."
echo "Edit /opt/fm-weather/.env with the Android serial."
echo "Verify the device before starting the service."
echo "The service has NOT been started automatically."
