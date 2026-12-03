"""Configuration and .env loader for the FM Weather local backend."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROTOTYPE_DISCLAIMER = (
    "Eğitim amaçlı otomatik FM özeti; hata içerebilir, resmî meteorolojik uyarıların yerine geçmez."
)


def load_dotenv(path: str | Path = ".env") -> None:
    """Load KEY=VALUE pairs from a local .env file without overriding existing env vars."""
    env_path = Path(path)
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and not os.environ.get(key):
            os.environ[key] = value


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        val = int(os.environ.get(name, str(default)).strip())
        return val if val >= minimum else default
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    host: str = "0.0.0.0"
    port: int = 5000
    db_path: str = "data/fm_weather.db"
    api_token: str = ""
    auth_require_read: bool = False
    telemetry_retention_hours: int = 24
    telemetry_max_rows: int = 50_000
    telemetry_stale_seconds: int = 10
    bulletin_stale_seconds: int = 5400
    min_free_disk_mib: int = 256
    max_ws_message_bytes: int = 65_536
    cors_origins: tuple[str, ...] = ("*",)

    @classmethod
    def from_env(cls) -> Settings:
        raw_cors = os.environ.get("FM_CORS_ORIGINS", "*").strip()
        origins = ("*",) if not raw_cors or raw_cors == "*" else tuple(
            o.strip() for o in raw_cors.split(",") if o.strip()
        )
        return cls(
            host=os.environ.get("FM_HOST", "0.0.0.0").strip() or "0.0.0.0",
            port=_env_int("FM_PORT", 5000, minimum=1),
            db_path=os.environ.get("FM_DB_PATH", "data/fm_weather.db").strip() or "data/fm_weather.db",
            api_token=os.environ.get("FM_API_TOKEN", "").strip(),
            auth_require_read=_env_bool("FM_AUTH_REQUIRE_READ", False),
            telemetry_retention_hours=_env_int("FM_TELEMETRY_RETENTION_HOURS", 24),
            telemetry_max_rows=_env_int("FM_TELEMETRY_MAX_ROWS", 50_000, minimum=100),
            telemetry_stale_seconds=_env_int("FM_TELEMETRY_STALE_SECONDS", 10),
            bulletin_stale_seconds=_env_int("FM_BULLETIN_STALE_SECONDS", 5400),
            min_free_disk_mib=_env_int("FM_MIN_FREE_DISK_MIB", 256),
            max_ws_message_bytes=_env_int("FM_MAX_WS_BYTES", 65_536, minimum=4096),
            cors_origins=origins,
        )
