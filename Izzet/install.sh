#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/fm-weather-backend"
SERVICE_USER="fmweather-api"
SERVICE_FILE="/etc/systemd/system/fm-weather-backend.service"
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$(id -u)" -ne 0 ]; then
    echo "Run with: sudo bash install.sh"
    exit 1
fi

echo "[1/5] Installing Python dependencies..."
apt-get update
apt-get install -y python3 python3-venv

echo "[2/5] Creating service user and app directory..."
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
    useradd --system --create-home --shell /usr/sbin/nologin "$SERVICE_USER"
fi

mkdir -p "$APP_DIR"/{app,tests,data}
install -m 644 "$SOURCE_DIR/requirements.txt" "$SOURCE_DIR/.env.example" "$SOURCE_DIR/README.md" "$SOURCE_DIR/API_CONTRACT.md" "$APP_DIR/"
install -m 644 "$SOURCE_DIR"/app/*.py "$APP_DIR/app/"
install -m 644 "$SOURCE_DIR"/tests/*.py "$APP_DIR/tests/"

if [ ! -f "$APP_DIR/.env" ]; then
    cp "$SOURCE_DIR/.env.example" "$APP_DIR/.env"
    sed -i 's|^FM_DB_PATH=.*|FM_DB_PATH=/opt/fm-weather-backend/data/fm_weather.db|' "$APP_DIR/.env"
    chmod 600 "$APP_DIR/.env"
fi
chown -R "$SERVICE_USER:$SERVICE_USER" "$APP_DIR"

echo "[3/5] Creating Python venv and installing packages..."
runuser -u "$SERVICE_USER" -- python3 -m venv "$APP_DIR/.venv"
runuser -u "$SERVICE_USER" -- "$APP_DIR/.venv/bin/python" -m pip install -r "$APP_DIR/requirements.txt"

echo "[4/5] Running automated tests..."
cd "$APP_DIR"
runuser -u "$SERVICE_USER" -- env PYTHONPATH="$APP_DIR" "$APP_DIR/.venv/bin/python" -m unittest discover -s tests -v

echo "[5/5] Installing and enabling systemd service (R5)..."
install -m 644 "$SOURCE_DIR/fm-weather-backend.service" "$SERVICE_FILE"
systemctl daemon-reload
systemd-analyze verify "$SERVICE_FILE" || true
systemctl enable --now fm-weather-backend.service

echo "Kurulum tamamlandi. Kontrol: curl -s http://127.0.0.1:5000/api/health"
