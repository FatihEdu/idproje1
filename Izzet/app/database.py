"""Atomic SQLite (WAL + synchronous=FULL) persistence for weather bulletins and FM/GPS telemetry."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.config import PROTOTYPE_DISCLAIMER, Settings
from app.schemas import (
    RadioTelemetryInput,
    WeatherBulletinInput,
    normalize_city_key,
    turkish_sort_key,
)

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS weather_bulletins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schema_version TEXT NOT NULL,
    kaynak_kesit_id TEXT NOT NULL UNIQUE,
    job_id TEXT NULL,
    zaman TEXT NOT NULL,
    received_at_utc TEXT NOT NULL,
    hava_durumu_anonsu_mu INTEGER NOT NULL,
    genel_ozet TEXT NULL,
    inceleme_bayragi INTEGER NOT NULL,
    kaynak_istasyon TEXT NOT NULL,
    ham_transkript TEXT NULL,
    stt_sn REAL NULL,
    cikarim_sn REAL NULL,
    toplam_sn REAL NULL,
    validation_notes_json TEXT NOT NULL,
    raw_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_weather_bulletins_received
    ON weather_bulletins (received_at_utc DESC, id DESC);

CREATE TABLE IF NOT EXISTS weather_forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bulletin_id INTEGER NOT NULL,
    sehir TEXT NOT NULL,
    sehir_key TEXT NOT NULL,
    sicaklik REAL NULL,
    en_dusuk_sicaklik REAL NULL,
    en_yuksek_sicaklik REAL NULL,
    durum TEXT NOT NULL,
    zaman TEXT NOT NULL,
    kaynak_kesit_id TEXT NOT NULL,
    kaynak_istasyon TEXT NOT NULL,
    inceleme_bayragi INTEGER NOT NULL,
    received_at_utc TEXT NOT NULL,
    FOREIGN KEY (bulletin_id) REFERENCES weather_bulletins(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_weather_forecasts_bulletin ON weather_forecasts (bulletin_id);
CREATE INDEX IF NOT EXISTS idx_weather_forecasts_sehir_key ON weather_forecasts (sehir_key, id DESC);

CREATE TABLE IF NOT EXISTS radio_telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schema_version INTEGER NOT NULL,
    sample_id TEXT NOT NULL UNIQUE,
    observed_at_host_utc TEXT NOT NULL,
    received_at_utc TEXT NOT NULL,
    fm_valid INTEGER NOT NULL,
    frequency_khz INTEGER NULL,
    snr_raw REAL NULL,
    rssi_raw REAL NULL,
    snr_quality TEXT NULL,
    status_age_ms REAL NULL,
    rds_state TEXT NULL,
    rds_ps TEXT NULL,
    rds_rt TEXT NULL,
    rds_pi INTEGER NULL,
    rds_ecc INTEGER NULL,
    gps_position_valid INTEGER NOT NULL,
    gps_latitude REAL NULL,
    gps_longitude REAL NULL,
    gps_accuracy_m REAL NULL,
    gps_fix_age_ms REAL NULL,
    gps_time_estimated_utc TEXT NULL,
    gps_time_quality TEXT NULL,
    gps_time_estimate_usable INTEGER NOT NULL,
    gps_time_source TEXT NULL,
    gps_time_anchor_origin TEXT NULL,
    gps_time_is_authoritative_utc INTEGER NOT NULL,
    gps_time_accuracy_bound_ms REAL NULL,
    gps_time_last_verified_sync_age_ms REAL NULL,
    errors_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_radio_telemetry_received
    ON radio_telemetry (received_at_utc DESC, id DESC);
"""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _age_seconds(iso_utc: str, now_utc: datetime) -> float:
    try:
        dt = datetime.fromisoformat(iso_utc.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, round((now_utc - dt.astimezone(timezone.utc)).total_seconds(), 1))
    except ValueError:
        return 0.0


class Database:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db_path = Path(settings.db_path).resolve()
        self._write_lock = threading.Lock()
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        if not self._initialized:
            self.initialize()
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    def initialize(self) -> None:
        with self._write_lock:
            if self._initialized:
                return
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5.0)
            try:
                conn.executescript(SCHEMA_SQL)
                conn.commit()
            finally:
                conn.close()
            self._initialized = True

    # ------------------------------------------------------------------
    # Weather bulletins & city forecasts
    # ------------------------------------------------------------------

    def upsert_bulletin(
        self,
        bulletin: WeatherBulletinInput,
        validation_notes: list[str],
    ) -> dict[str, Any]:
        now_iso = _utc_now().isoformat()
        raw_json = json.dumps(bulletin.model_dump(), ensure_ascii=False, sort_keys=True, allow_nan=False)
        notes_json = json.dumps(validation_notes, ensure_ascii=False)
        perf = bulletin.performans

        with self._write_lock, closing(self._connect()) as conn:
            conn.execute("PRAGMA synchronous = FULL;")
            with conn:
                existing = conn.execute(
                    "SELECT id, raw_json, received_at_utc FROM weather_bulletins WHERE kaynak_kesit_id = ?",
                    (bulletin.kaynak_kesit_id,),
                ).fetchone()

                if existing is not None and existing["raw_json"] == raw_json:
                    bulletin_id = int(existing["id"])
                    duplicate, updated, received_at = True, False, existing["received_at_utc"]
                else:
                    duplicate = False
                    received_at = now_iso
                    params = (
                        bulletin.schema_version,
                        bulletin.kaynak_kesit_id,
                        bulletin.job_id,
                        bulletin.zaman,
                        now_iso,
                        int(bulletin.hava_durumu_anonsu_mu),
                        bulletin.genel_ozet,
                        int(bulletin.inceleme_bayragi),
                        bulletin.kaynak_istasyon,
                        bulletin.ham_transkript,
                        perf.stt_sn if perf else None,
                        perf.cikarim_sn if perf else None,
                        perf.toplam_sn if perf else None,
                        notes_json,
                        raw_json,
                    )
                    if existing is not None:
                        updated = True
                        bulletin_id = int(existing["id"])
                        conn.execute(
                            """
                            UPDATE weather_bulletins SET
                                schema_version=?, kaynak_kesit_id=?, job_id=?, zaman=?, received_at_utc=?,
                                hava_durumu_anonsu_mu=?, genel_ozet=?, inceleme_bayragi=?, kaynak_istasyon=?,
                                ham_transkript=?, stt_sn=?, cikarim_sn=?, toplam_sn=?,
                                validation_notes_json=?, raw_json=?
                            WHERE id=?
                            """,
                            (*params, bulletin_id),
                        )
                        conn.execute("DELETE FROM weather_forecasts WHERE bulletin_id = ?", (bulletin_id,))
                    else:
                        updated = False
                        cur = conn.execute(
                            """
                            INSERT INTO weather_bulletins (
                                schema_version, kaynak_kesit_id, job_id, zaman, received_at_utc,
                                hava_durumu_anonsu_mu, genel_ozet, inceleme_bayragi, kaynak_istasyon,
                                ham_transkript, stt_sn, cikarim_sn, toplam_sn, validation_notes_json, raw_json
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            params,
                        )
                        bulletin_id = int(cur.lastrowid)

                    for f in bulletin.tahminler:
                        conn.execute(
                            """
                            INSERT INTO weather_forecasts (
                                bulletin_id, sehir, sehir_key, sicaklik, en_dusuk_sicaklik, en_yuksek_sicaklik,
                                durum, zaman, kaynak_kesit_id, kaynak_istasyon, inceleme_bayragi, received_at_utc
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                bulletin_id,
                                f.sehir,
                                normalize_city_key(f.sehir),
                                f.sicaklik,
                                f.en_dusuk_sicaklik,
                                f.en_yuksek_sicaklik,
                                f.durum,
                                f.zaman or bulletin.zaman,
                                f.kaynak_kesit_id or bulletin.kaynak_kesit_id,
                                bulletin.kaynak_istasyon,
                                int(f.inceleme_bayragi),
                                now_iso,
                            ),
                        )

        full = self.get_bulletin(str(bulletin_id))
        return {
            "bulletin_id": bulletin_id,
            "duplicate": duplicate,
            "updated": updated,
            "received_at_utc": received_at,
            "bulletin": full,
        }

    def get_latest_bulletin(self) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT id FROM weather_bulletins ORDER BY received_at_utc DESC, id DESC LIMIT 1"
            ).fetchone()
            return self._read_bulletin(conn, int(row["id"])) if row else None

    def get_bulletin(self, id_or_kesit_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = None
            if id_or_kesit_id.isdigit():
                row = conn.execute("SELECT id FROM weather_bulletins WHERE id = ?", (int(id_or_kesit_id),)).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT id FROM weather_bulletins WHERE kaynak_kesit_id = ?", (id_or_kesit_id,)
                ).fetchone()
            return self._read_bulletin(conn, int(row["id"])) if row else None

    def get_latest_per_city(self, inceleme_bayragi: bool | None = None) -> list[dict[str, Any]]:
        now = _utc_now()
        where = ""
        params: list[Any] = []
        if inceleme_bayragi is not None:
            where = "WHERE wf.inceleme_bayragi = ?"
            params.append(int(inceleme_bayragi))

        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"""
                SELECT wf.* FROM weather_forecasts wf
                INNER JOIN (
                    SELECT sehir_key, MAX(id) AS max_id FROM weather_forecasts GROUP BY sehir_key
                ) latest ON wf.id = latest.max_id
                {where}
                """,
                params,
            ).fetchall()

        cities = [self._map_forecast(r, now) for r in rows]
        cities.sort(key=lambda c: turkish_sort_key(c["sehir"]))
        return cities

    def get_city_detail(self, city_query: str, limit: int = 25) -> dict[str, Any] | None:
        key = normalize_city_key(city_query)
        if not key:
            return None
        limit = max(1, min(limit, 200))
        now = _utc_now()

        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM weather_forecasts WHERE sehir_key = ? ORDER BY id DESC LIMIT ?",
                (key, limit),
            ).fetchall()

        if not rows:
            return None
        history = [self._map_forecast(r, now) for r in rows]
        return {
            "sehir": history[0]["sehir"],
            "latest": history[0],
            "history": history,
            "uyari": PROTOTYPE_DISCLAIMER,
        }

    def list_bulletins(
        self,
        limit: int = 20,
        offset: int = 0,
        sehir: str | None = None,
        inceleme_bayragi: bool | None = None,
    ) -> dict[str, Any]:
        limit = max(1, min(limit, 100))
        offset = max(0, offset)
        conds: list[str] = []
        params: list[Any] = []

        if inceleme_bayragi is not None:
            conds.append("b.inceleme_bayragi = ?")
            params.append(int(inceleme_bayragi))
        if sehir and sehir.strip():
            conds.append(
                "EXISTS (SELECT 1 FROM weather_forecasts f WHERE f.bulletin_id = b.id AND f.sehir_key = ?)"
            )
            params.append(normalize_city_key(sehir))

        where = f"WHERE {' AND '.join(conds)}" if conds else ""
        now = _utc_now()

        with closing(self._connect()) as conn:
            total = int(conn.execute(f"SELECT COUNT(*) FROM weather_bulletins b {where}", params).fetchone()[0])
            rows = conn.execute(
                f"""
                SELECT b.id, b.kaynak_kesit_id, b.zaman, b.received_at_utc, b.kaynak_istasyon,
                       b.genel_ozet, b.inceleme_bayragi,
                       (SELECT COUNT(*) FROM weather_forecasts f WHERE f.bulletin_id = b.id) AS tahmin_sayisi
                FROM weather_bulletins b
                {where}
                ORDER BY b.received_at_utc DESC, b.id DESC
                LIMIT ? OFFSET ?
                """,
                (*params, limit, offset),
            ).fetchall()

        items = []
        for r in rows:
            age = _age_seconds(r["received_at_utc"], now)
            items.append({
                "id": r["id"],
                "kaynak_kesit_id": r["kaynak_kesit_id"],
                "zaman": r["zaman"],
                "received_at_utc": r["received_at_utc"],
                "age_seconds": age,
                "stale": age > self.settings.bulletin_stale_seconds,
                "kaynak_istasyon": r["kaynak_istasyon"],
                "genel_ozet": r["genel_ozet"],
                "inceleme_bayragi": bool(r["inceleme_bayragi"]),
                "tahmin_sayisi": r["tahmin_sayisi"],
            })

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": items,
            "uyari": PROTOTYPE_DISCLAIMER,
        }

    # ------------------------------------------------------------------
    # Radio / GPS Telemetry (Nurettin TELEMETRY.md v1)
    # ------------------------------------------------------------------

    def save_telemetry(self, sample: RadioTelemetryInput) -> dict[str, Any]:
        now_iso = _utc_now().isoformat()
        errors_json = json.dumps(sample.errors, ensure_ascii=False)
        fm, rds, gps = sample.fm, sample.fm.rds, sample.gps

        with self._write_lock, closing(self._connect()) as conn:
            conn.execute("PRAGMA synchronous = FULL;")
            with conn:
                existing = conn.execute(
                    "SELECT id, received_at_utc FROM radio_telemetry WHERE sample_id = ?",
                    (sample.sample_id,),
                ).fetchone()
                if existing is not None:
                    row_id, duplicate, received_at = int(existing["id"]), True, existing["received_at_utc"]
                else:
                    cur = conn.execute(
                        """
                        INSERT INTO radio_telemetry (
                            schema_version, sample_id, observed_at_host_utc, received_at_utc,
                            fm_valid, frequency_khz, snr_raw, rssi_raw, snr_quality, status_age_ms,
                            rds_state, rds_ps, rds_rt, rds_pi, rds_ecc,
                            gps_position_valid, gps_latitude, gps_longitude, gps_accuracy_m, gps_fix_age_ms,
                            gps_time_estimated_utc, gps_time_quality, gps_time_estimate_usable,
                            gps_time_source, gps_time_anchor_origin, gps_time_is_authoritative_utc,
                            gps_time_accuracy_bound_ms, gps_time_last_verified_sync_age_ms, errors_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            sample.schema_version, sample.sample_id, sample.observed_at_host_utc, now_iso,
                            int(fm.valid), fm.frequency_khz, fm.snr_raw, fm.rssi_raw, fm.snr_quality, fm.status_age_ms,
                            fm.rds_state, rds.ps, rds.rt, rds.pi, rds.ecc,
                            int(gps.position_valid), gps.latitude, gps.longitude, gps.accuracy_m, gps.fix_age_ms,
                            gps.time_estimated_utc, gps.time_quality, int(gps.time_estimate_usable),
                            gps.time_source, gps.time_anchor_origin, int(gps.time_is_authoritative_utc),
                            gps.time_accuracy_bound_ms, gps.time_last_verified_sync_age_ms, errors_json,
                        ),
                    )
                    row_id, duplicate, received_at = int(cur.lastrowid), False, now_iso

        record = {
            "id": row_id,
            "received_at_utc": received_at,
            "age_seconds": 0.0,
            "stale": False,
            "status": "live",
            **sample.model_dump(),
        }
        return {"id": row_id, "duplicate": duplicate, "received_at_utc": received_at, "record": record}

    def get_latest_telemetry(self) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM radio_telemetry ORDER BY id DESC LIMIT 1").fetchone()

        if row is None:
            return {"available": False, "status": "unknown", "stale": True, "age_seconds": None, "sample": None}

        now = _utc_now()
        age = _age_seconds(row["received_at_utc"], now)
        stale = age > self.settings.telemetry_stale_seconds
        status = "stale" if stale else "live"

        sample = {
            "id": row["id"],
            "schema_version": row["schema_version"],
            "sample_id": row["sample_id"],
            "observed_at_host_utc": row["observed_at_host_utc"],
            "received_at_utc": row["received_at_utc"],
            "age_seconds": age,
            "stale": stale,
            "status": status,
            "fm": {
                "valid": bool(row["fm_valid"]),
                "frequency_khz": row["frequency_khz"],
                "snr_raw": row["snr_raw"],
                "rssi_raw": row["rssi_raw"],
                "snr_quality": row["snr_quality"],
                "status_age_ms": row["status_age_ms"],
                "rds_state": row["rds_state"],
                "rds": {
                    "ps": row["rds_ps"],
                    "rt": row["rds_rt"],
                    "pi": row["rds_pi"],
                    "ecc": row["rds_ecc"],
                },
            },
            "gps": {
                "position_valid": bool(row["gps_position_valid"]),
                "latitude": row["gps_latitude"],
                "longitude": row["gps_longitude"],
                "accuracy_m": row["gps_accuracy_m"],
                "fix_age_ms": row["gps_fix_age_ms"],
                "time_estimated_utc": row["gps_time_estimated_utc"],
                "time_quality": row["gps_time_quality"],
                "time_estimate_usable": bool(row["gps_time_estimate_usable"]),
                "time_source": row["gps_time_source"],
                "time_anchor_origin": row["gps_time_anchor_origin"],
                "time_is_authoritative_utc": bool(row["gps_time_is_authoritative_utc"]),
                "time_accuracy_bound_ms": row["gps_time_accuracy_bound_ms"],
                "time_last_verified_sync_age_ms": row["gps_time_last_verified_sync_age_ms"],
            },
            "errors": json.loads(row["errors_json"]),
        }
        return {"available": True, "status": status, "stale": stale, "age_seconds": age, "sample": sample}

    def get_telemetry_history(
        self, limit: int = 120, minutes: int | None = None, ascending: bool = True
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 2000))
        where = ""
        params: list[Any] = []
        if minutes is not None and minutes > 0:
            cutoff = (_utc_now() - timedelta(minutes=minutes)).isoformat()
            where = "WHERE received_at_utc >= ?"
            params.append(cutoff)

        order = "ASC" if ascending else "DESC"
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM (
                    SELECT id, sample_id, observed_at_host_utc, received_at_utc,
                           fm_valid, frequency_khz, snr_raw, rssi_raw, snr_quality, status_age_ms,
                           rds_state, rds_ps, rds_rt,
                           gps_position_valid, gps_latitude, gps_longitude, gps_accuracy_m,
                           gps_time_quality, gps_time_estimate_usable, errors_json
                    FROM radio_telemetry {where}
                    ORDER BY id DESC LIMIT ?
                ) sub ORDER BY id {order}
                """,
                (*params, limit),
            ).fetchall()

        return [
            {
                "id": r["id"],
                "sample_id": r["sample_id"],
                "observed_at_host_utc": r["observed_at_host_utc"],
                "received_at_utc": r["received_at_utc"],
                "fm_valid": bool(r["fm_valid"]),
                "frequency_khz": r["frequency_khz"],
                "snr_raw": r["snr_raw"],
                "rssi_raw": r["rssi_raw"],
                "snr_quality": r["snr_quality"],
                "status_age_ms": r["status_age_ms"],
                "rds_state": r["rds_state"],
                "rds_ps": r["rds_ps"],
                "rds_rt": r["rds_rt"],
                "gps_position_valid": bool(r["gps_position_valid"]),
                "gps_latitude": r["gps_latitude"],
                "gps_longitude": r["gps_longitude"],
                "gps_accuracy_m": r["gps_accuracy_m"],
                "gps_time_quality": r["gps_time_quality"],
                "gps_time_estimate_usable": bool(r["gps_time_estimate_usable"]),
                "errors": json.loads(r["errors_json"]),
            }
            for r in rows
        ]

    def prune_old_telemetry(self, retention_hours: int | None = None, max_rows: int | None = None) -> int:
        hours = max(1, retention_hours or self.settings.telemetry_retention_hours)
        cap = max(100, max_rows or self.settings.telemetry_max_rows)
        cutoff = (_utc_now() - timedelta(hours=hours)).isoformat()

        with self._write_lock, closing(self._connect()) as conn:
            with conn:
                c1 = conn.execute("DELETE FROM radio_telemetry WHERE received_at_utc < ?", (cutoff,)).rowcount
                c2 = conn.execute(
                    "DELETE FROM radio_telemetry WHERE id NOT IN (SELECT id FROM radio_telemetry ORDER BY id DESC LIMIT ?)",
                    (cap,),
                ).rowcount
                return int(c1 + c2)

    def get_stats(self) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM weather_bulletins) AS bulletins,
                    (SELECT COUNT(*) FROM weather_forecasts) AS forecasts,
                    (SELECT COUNT(DISTINCT sehir_key) FROM weather_forecasts) AS cities,
                    (SELECT COUNT(*) FROM radio_telemetry) AS telemetry_samples,
                    (SELECT received_at_utc FROM weather_bulletins ORDER BY received_at_utc DESC, id DESC LIMIT 1) AS last_bulletin,
                    (SELECT received_at_utc FROM radio_telemetry ORDER BY id DESC LIMIT 1) AS last_telemetry
                """
            ).fetchone()
        return dict(row)

    # ------------------------------------------------------------------
    # Internal mappers
    # ------------------------------------------------------------------

    def _read_bulletin(self, conn: sqlite3.Connection, bulletin_id: int) -> dict[str, Any] | None:
        r = conn.execute("SELECT * FROM weather_bulletins WHERE id = ?", (bulletin_id,)).fetchone()
        if r is None:
            return None
        now = _utc_now()
        age = _age_seconds(r["received_at_utc"], now)
        f_rows = conn.execute(
            "SELECT * FROM weather_forecasts WHERE bulletin_id = ? ORDER BY id ASC", (bulletin_id,)
        ).fetchall()

        perf = None
        if r["stt_sn"] is not None or r["cikarim_sn"] is not None or r["toplam_sn"] is not None:
            perf = {"stt_sn": r["stt_sn"], "cikarim_sn": r["cikarim_sn"], "toplam_sn": r["toplam_sn"]}

        return {
            "id": r["id"],
            "schema_version": r["schema_version"],
            "kaynak_kesit_id": r["kaynak_kesit_id"],
            "job_id": r["job_id"],
            "zaman": r["zaman"],
            "received_at_utc": r["received_at_utc"],
            "age_seconds": age,
            "stale": age > self.settings.bulletin_stale_seconds,
            "hava_durumu_anonsu_mu": bool(r["hava_durumu_anonsu_mu"]),
            "genel_ozet": r["genel_ozet"],
            "inceleme_bayragi": bool(r["inceleme_bayragi"]),
            "kaynak_istasyon": r["kaynak_istasyon"],
            "ham_transkript": r["ham_transkript"],
            "performans": perf,
            "validation_notes": json.loads(r["validation_notes_json"]),
            "tahminler": [self._map_forecast(fr, now) for fr in f_rows],
            "uyari": PROTOTYPE_DISCLAIMER,
        }

    def _map_forecast(self, r: sqlite3.Row, now: datetime) -> dict[str, Any]:
        age = _age_seconds(r["received_at_utc"], now)
        return {
            "id": r["id"],
            "bulletin_id": r["bulletin_id"],
            "sehir": r["sehir"],
            "sicaklik": r["sicaklik"],
            "en_dusuk_sicaklik": r["en_dusuk_sicaklik"],
            "en_yuksek_sicaklik": r["en_yuksek_sicaklik"],
            "durum": r["durum"],
            "zaman": r["zaman"],
            "received_at_utc": r["received_at_utc"],
            "age_seconds": age,
            "stale": age > self.settings.bulletin_stale_seconds,
            "kaynak_kesit_id": r["kaynak_kesit_id"],
            "kaynak_istasyon": r["kaynak_istasyon"],
            "inceleme_bayragi": bool(r["inceleme_bayragi"]),
        }
