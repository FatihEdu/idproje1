"""Unit, R3 acceptance (20/20), TELEMETRY.md v1, SQLite persistence (R5), HTTP & WebSocket tests."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import PROTOTYPE_DISCLAIMER, Settings
from app.main import create_app
from app.schemas import (
    classify_snr,
    normalize_city_key,
    validate_telemetry_json,
    validate_weather_json,
)


def make_bulletin(
    kesit_id: str,
    *,
    is_weather: bool = True,
    review_flag: bool = False,
    genel_ozet: str | None = None,
    forecasts: list[tuple[str, float | None, float | None, float | None, str, bool]] | None = None,
    station: str | None = "TRT FM",
) -> dict:
    tahminler = [
        {
            "sehir": s,
            "sicaklik": t,
            "en_dusuk_sicaklik": lo,
            "en_yuksek_sicaklik": hi,
            "durum": d,
            "zaman": "2026-12-03T14:00:00",
            "kaynak_kesit_id": kesit_id,
            "inceleme_bayragi": f,
        }
        for (s, t, lo, hi, d, f) in (forecasts or [])
    ]
    return {
        "schema_version": "1.0",
        "kaynak_kesit_id": kesit_id,
        "zaman": "2026-12-03T14:00:00",
        "hava_durumu_anonsu_mu": is_weather,
        "genel_ozet": genel_ozet,
        "inceleme_bayragi": review_flag,
        "tahminler": tahminler,
        "job_id": kesit_id,
        "kaynak_istasyon": station,
        "ham_transkript": "Örnek bülten transkripti." if is_weather else "Haber/müzik yayını.",
        "performans": {"stt_sn": 3.5, "cikarim_sn": 0.141, "toplam_sn": 3.641},
    }


def make_twenty_acceptance_samples() -> list[dict]:
    """Mirrors Ahmet/tests/test_acceptance.py (12 weather bulletins B01..B12 + 8 non-weather D13..D20)."""
    samples = [
        make_bulletin("B01", forecasts=[("Balıkesir", 9, 6, 9, "Parçalı ve Çok Bulutlu", False), ("Bursa", 8, 7, 8, "Parçalı ve Çok Bulutlu", False), ("İstanbul", 9, 6, 9, "Parçalı ve Çok Bulutlu", False)]),
        make_bulletin("B02", forecasts=[("İzmir", 14, 10, 14, "Sağanak Yağışlı", False), ("Manisa", 11, 7, 11, "Sağanak Yağışlı", False), ("Muğla", 16, 4, 16, "Sağanak Yağışlı", False)]),
        make_bulletin("B03", forecasts=[("Adana", 20, 9, 20, "Açık", False), ("Antalya", 21, 13, 21, "Açık", False), ("Mersin", 21, 11, 21, "Açık", False)]),
        make_bulletin("B04", review_flag=True, forecasts=[("Ankara", 5, 2, 5, "bilinmiyor", True), ("Eskişehir", 4, 3, 4, "bilinmiyor", True), ("Konya", 6, 3, 6, "bilinmiyor", True), ("Sivas", 5, 2, 5, "bilinmiyor", True)]),
        make_bulletin("B05", forecasts=[("Samsun", 8, 7, 8, "Yağmurlu", False), ("Trabzon", 12, 11, 12, "Yağmurlu", False), ("Rize", 11, 10, 11, "Yağmurlu", False), ("Zonguldak", 9, 8, 9, "Yağmurlu", False)]),
        make_bulletin("B06", forecasts=[("Erzurum", 2, 1, 2, "Kar Yağışlı", False), ("Kars", 2, -2, 2, "Kar Yağışlı", False), ("Van", 8, 2, 8, "Kar Yağışlı", False), ("Malatya", 9, 4, 9, "Kar Yağışlı", False)]),
        make_bulletin("B07", forecasts=[("Diyarbakır", 11, 8, 11, "Sağanak Yağışlı", False), ("Gaziantep", 12, 7, 12, "Sağanak Yağışlı", False), ("Şanlıurfa", 15, 9, 15, "Sağanak Yağışlı", False)]),
        make_bulletin("B08", review_flag=True, forecasts=[("Çanakkale", 5, 2, 5, "bilinmiyor", True), ("Edirne", 2, -1, 2, "bilinmiyor", True), ("Tekirdağ", 8, 5, 8, "bilinmiyor", True)]),
        make_bulletin("B09", review_flag=True, forecasts=[("Aydın", 18, 8, 18, "bilinmiyor", True), ("Denizli", 13, 5, 13, "bilinmiyor", True), ("Kütahya", 2, 1, 2, "bilinmiyor", True), ("Uşak", 8, 3, 8, "bilinmiyor", True)]),
        make_bulletin("B10", review_flag=True, forecasts=[("Hatay", 17, 8, 17, "bilinmiyor", True), ("Kahramanmaraş", 15, 7, 15, "bilinmiyor", True), ("Osmaniye", 20, 8, 20, "bilinmiyor", True)]),
        make_bulletin("B11", review_flag=True, forecasts=[("Kayseri", 8, 8, None, "Bulutlu", True), ("Niğde", 8, -1, 8, "Bulutlu", False), ("Yozgat", 1, -2, 1, "Bulutlu", False)]),
        make_bulletin("B12", forecasts=[("Amasya", 5, 3, 5, "Sağanak Yağışlı", False), ("Artvin", 6, 5, 6, "Sağanak Yağışlı", False), ("Çorum", 5, 2, 5, "Sağanak Yağışlı", False), ("Giresun", 9, 8, 9, "Sağanak Yağışlı", False)]),
    ]
    for i in range(13, 21):
        samples.append(make_bulletin(f"D{i}", is_weather=False, forecasts=[]))
    return samples


def make_telemetry(
    sample_id: str = "example-sample",
    *,
    fm_valid: bool = True,
    snr_raw: float | None = 23,
    rssi_raw: float | None = -78,
    frequency_khz: int | None = 103000,
    rds_ps: str | None = "TEST FM",
    gps_valid: bool = False,
    lat: float | None = None,
    lon: float | None = None,
    errors: dict | None = None,
) -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "schema_version": 1,
        "sample_id": sample_id,
        "observed_at_host_utc": now_iso,
        "fm": {
            "valid": fm_valid,
            "frequency_khz": frequency_khz if fm_valid else None,
            "snr_raw": snr_raw if fm_valid else None,
            "rssi_raw": rssi_raw if fm_valid else None,
            "snr_quality": classify_snr(snr_raw) if fm_valid else None,
            "status_age_ms": 100,
            "rds_state": "RECEIVING" if fm_valid else None,
            "rds": {
                "ps": rds_ps if fm_valid else None,
                "rt": "Hava durumu" if fm_valid else None,
                "pi": 123 if fm_valid else None,
                "ecc": None,
            },
        },
        "gps": {
            "position_valid": gps_valid,
            "latitude": lat if gps_valid else None,
            "longitude": lon if gps_valid else None,
            "accuracy_m": 5.0 if gps_valid else None,
            "fix_age_ms": 100 if gps_valid else None,
            "time_estimated_utc": now_iso,
            "time_quality": "GNSS_FIX_TIME" if gps_valid else "NMEA_TIME_UNVERIFIED",
            "time_estimate_usable": True,
            "time_source": "GPS_MONOTONIC" if gps_valid else "NMEA_MONOTONIC",
            "time_anchor_origin": "GPS_FIX" if gps_valid else None,
            "time_is_authoritative_utc": False,
            "time_accuracy_bound_ms": None,
            "time_last_verified_sync_age_ms": None,
        },
        "errors": errors or {},
    }


class ValidationTests(unittest.TestCase):
    def test_r3_twenty_samples_all_valid(self):
        samples = make_twenty_acceptance_samples()
        self.assertEqual(len(samples), 20)
        for s in samples:
            bulletin, _ = validate_weather_json(json.dumps(s, ensure_ascii=False))
            self.assertEqual(bulletin.kaynak_kesit_id, s["kaynak_kesit_id"])

    def test_r3_missing_temp_stays_null_and_forces_review_flag(self):
        payload = make_bulletin(
            "missing_01",
            review_flag=False,
            station=None,
            forecasts=[("Kayseri", None, None, None, "Bulutlu", False)],
        )
        bulletin, notes = validate_weather_json(json.dumps(payload, ensure_ascii=False))
        self.assertTrue(bulletin.inceleme_bayragi)
        self.assertTrue(bulletin.tahminler[0].inceleme_bayragi)
        self.assertIsNone(bulletin.tahminler[0].sicaklik)
        self.assertIsNone(bulletin.tahminler[0].en_dusuk_sicaklik)
        self.assertIsNone(bulletin.tahminler[0].en_yuksek_sicaklik)
        self.assertEqual(bulletin.kaynak_istasyon, "bilinmiyor")
        self.assertTrue(len(notes) > 0)

    def test_maritime_summary_only_bulletin_valid(self):
        payload = make_bulletin("deniz_01", review_flag=True, genel_ozet="Karadeniz'de fırtınamsı rüzgar.", forecasts=[])
        bulletin, _ = validate_weather_json(json.dumps(payload, ensure_ascii=False))
        self.assertEqual(bulletin.genel_ozet, "Karadeniz'de fırtınamsı rüzgar.")
        self.assertEqual(bulletin.tahminler, [])
        self.assertTrue(bulletin.inceleme_bayragi)

    def test_inverted_min_max_sets_review_flag_without_swapping(self):
        payload = make_bulletin("inv_01", review_flag=False, forecasts=[("Ankara", 4, 10, 4, "Açık", False)])
        bulletin, notes = validate_weather_json(json.dumps(payload, ensure_ascii=False))
        self.assertTrue(bulletin.inceleme_bayragi)
        self.assertEqual(bulletin.tahminler[0].en_dusuk_sicaklik, 10)
        self.assertEqual(bulletin.tahminler[0].en_yuksek_sicaklik, 4)
        self.assertTrue(len(notes) > 0)

    def test_invalid_weather_payloads_rejected(self):
        bad_cases = [
            "",
            "not json",
            "[]",
            "{}",
            json.dumps(make_bulletin("x", is_weather=True, forecasts=[], genel_ozet=None)),
            json.dumps(make_bulletin("x", is_weather=False, forecasts=[("Ankara", 5, 2, 5, "Açık", False)])),
            '{"schema_version":"1.0","kaynak_kesit_id":"k","zaman":"2026-12-03T14:00:00","hava_durumu_anonsu_mu":true,"inceleme_bayragi":false,"tahminler":[{"sehir":"Ankara","sicaklik":"9","durum":"Açık","inceleme_bayragi":false}]}',
            '{"schema_version":"1.0","kaynak_kesit_id":"k","zaman":"2026-12-03T14:00:00","hava_durumu_anonsu_mu":true,"inceleme_bayragi":false,"tahminler":[{"sehir":"Ankara","sicaklik":136,"durum":"Açık","inceleme_bayragi":false}]}',
            '{"schema_version":"1.0","kaynak_kesit_id":"k","zaman":"2026-12-03T14:00:00","hava_durumu_anonsu_mu":true,"inceleme_bayragi":false,"tahminler":[{"sehir":"Ankara","sicaklik":NaN,"durum":"Açık","inceleme_bayragi":false}]}',
            '{"schema_version":"1.0","kaynak_kesit_id":"k","zaman":"2026-12-03T14:00:00","hava_durumu_anonsu_mu":true,"inceleme_bayragi":false,"tahminler":[{"sehir":"Ankara","sicaklik":true,"durum":"Açık","inceleme_bayragi":false}]}',
        ]
        for raw in bad_cases:
            with self.assertRaises(Exception, msg=f"Should fail: {raw}"):
                validate_weather_json(raw)

    def test_turkish_city_normalization(self):
        cases = [
            ("İstanbul", "istanbul"), ("İSTANBUL", "istanbul"), ("Istanbul", "istanbul"),
            ("Şanlıurfa", "sanliurfa"), ("Iğdır", "igdir"), ("Çanakkale", "canakkale"),
            ("Diyarbakır", "diyarbakir"), ("Kahramanmaraş", "kahramanmaras"),
        ]
        for raw, expected in cases:
            self.assertEqual(normalize_city_key(raw), expected)

    def test_telemetry_md_v1_valid_and_edge_cases(self):
        # Standard sample
        sample = validate_telemetry_json(json.dumps(make_telemetry("s1")))
        self.assertEqual(sample.fm.snr_quality, "good")
        self.assertIsNone(sample.fm.rds.ecc)
        self.assertIsNone(sample.gps.latitude)
        self.assertFalse(sample.gps.time_is_authoritative_utc)

        # Missing/stale FM + valid GPS + independent error
        stale_fm = make_telemetry("s2", fm_valid=False, gps_valid=True, lat=41.0082, lon=28.9784, errors={"fm": "TimeoutError"})
        sample2 = validate_telemetry_json(json.dumps(stale_fm))
        self.assertFalse(sample2.fm.valid)
        self.assertIsNone(sample2.fm.snr_raw)
        self.assertTrue(sample2.gps.position_valid)
        self.assertEqual(sample2.errors["fm"], "TimeoutError")

        # GPS UNAVAILABLE time state (Nurettin offline GPS)
        gps_unavail = make_telemetry("s3")
        gps_unavail["gps"].update(
            time_estimated_utc=None, time_quality="UNAVAILABLE",
            time_estimate_usable=False, time_source="UNAVAILABLE",
        )
        sample3 = validate_telemetry_json(json.dumps(gps_unavail))
        self.assertEqual(sample3.gps.time_quality, "UNAVAILABLE")
        self.assertIsNone(sample3.gps.time_estimated_utc)

    def test_snr_boundaries_and_invalid_telemetry_rejected(self):
        for val, expected in [(14.9, "bad"), (15, "medium"), (19.9, "medium"), (20, "good"), (None, None)]:
            self.assertEqual(classify_snr(val), expected)

        bad_version = make_telemetry("bad1")
        bad_version["schema_version"] = 2
        with self.assertRaises(Exception):
            validate_telemetry_json(json.dumps(bad_version))

        bad_snr = make_telemetry("bad2", snr_raw=25)
        bad_snr["fm"]["snr_quality"] = "bad"
        with self.assertRaises(Exception):
            validate_telemetry_json(json.dumps(bad_snr))

        bad_freq = make_telemetry("bad3", frequency_khz=70000)
        with self.assertRaises(Exception):
            validate_telemetry_json(json.dumps(bad_freq))

        bad_ts = make_telemetry("bad4")
        bad_ts["observed_at_host_utc"] = "2026-12-03T11:00:00"  # missing UTC offset
        with self.assertRaises(Exception):
            validate_telemetry_json(json.dumps(bad_ts))


class ApiAndWebSocketIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "test.db")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _client(self, *, api_token: str = "", auth_require_read: bool = False) -> TestClient:
        app = create_app(Settings(db_path=self.db_path, api_token=api_token, auth_require_read=auth_require_read))
        return TestClient(app)

    def test_ahmet_to_sqlite_to_kerem_full_flow(self):
        with self._client() as client:
            # Empty initial state
            empty = client.get("/api/weather/latest")
            self.assertEqual(empty.status_code, 200)
            self.assertFalse(empty.json()["available"])
            self.assertEqual(empty.json()["uyari"], PROTOTYPE_DISCLAIMER)

            # Ahmet posts to default /api/telemetri
            b1 = make_bulletin("kesit_01", forecasts=[
                ("İstanbul", 9, 6, 9, "Parçalı ve Çok Bulutlu", False),
                ("Ankara", 5, 2, 5, "Açık", False),
                ("Şanlıurfa", 15, 9, 15, "Güneşli", False),
            ])
            r1 = client.post("/api/telemetri", json=b1)
            self.assertEqual(r1.status_code, 201)

            # Duplicate retry is idempotent
            dup = client.post("/api/telemetri", json=b1)
            self.assertEqual(dup.status_code, 200)
            self.assertTrue(dup.json()["duplicate"])

            # Second bulletin updates İstanbul and adds İzmir with missing max temp (R3 null + flag)
            b2 = make_bulletin("kesit_02", forecasts=[
                ("İstanbul", 12, 8, 12, "Güneşli", False),
                ("İzmir", 14, 14, None, "Sağanak Yağışlı", False),
            ])
            r2 = client.post("/api/weather/bulletins", json=b2)
            self.assertEqual(r2.status_code, 201)
            self.assertTrue(r2.json()["inceleme_bayragi"])

            # Latest per-city returns 4 cities with unescaped Turkish UTF-8
            cities_resp = client.get("/api/weather/cities")
            self.assertIn("İstanbul", cities_resp.text)
            self.assertIn("Şanlıurfa", cities_resp.text)
            cities = cities_resp.json()["cities"]
            self.assertEqual(len(cities), 4)
            by_name = {c["sehir"]: c for c in cities}
            self.assertEqual(by_name["İstanbul"]["sicaklik"], 12)
            self.assertIsNone(by_name["İzmir"]["en_yuksek_sicaklik"])
            self.assertTrue(by_name["İzmir"]["inceleme_bayragi"])

            # City detail works with Turkish & ASCII query variants
            for q in ("İstanbul", "Istanbul", "istanbul", "Şanlıurfa", "Sanliurfa"):
                self.assertEqual(client.get(f"/api/weather/cities/{q}").status_code, 200)

            ist = client.get("/api/weather/cities/Istanbul").json()
            self.assertEqual(ist["sehir"], "İstanbul")
            self.assertEqual(ist["latest"]["sicaklik"], 12)
            self.assertEqual(len(ist["history"]), 2)

            # Lookup by kaynak_kesit_id
            self.assertEqual(client.get("/api/weather/bulletins/kesit_01").status_code, 200)

    def test_r3_twenty_samples_over_http(self):
        with self._client() as client:
            samples = make_twenty_acceptance_samples()
            valid_count = 0
            stored_count = 0
            for s in samples:
                resp = client.post("/api/telemetri", json=s)
                self.assertIn(resp.status_code, (200, 201))
                body = resp.json()
                valid_count += int(body["schema_valid"])
                stored_count += int(body["stored"])

            self.assertEqual(valid_count, 20)
            self.assertEqual(stored_count, 12)
            self.assertEqual(client.get("/api/weather/bulletins?limit=50").json()["total"], 12)

            # Bad JSON returns 422
            bad = client.post("/api/telemetri", json={"bad": True})
            self.assertEqual(bad.status_code, 422)
            self.assertFalse(bad.json()["schema_valid"])

    def test_nurettin_http_fallback_history_and_pruning(self):
        with self._client() as client:
            for sid, snr in [("h1", 12), ("h2", 17), ("h3", 24)]:
                r = client.post("/api/telemetry/radio", json=make_telemetry(sid, snr_raw=snr))
                self.assertEqual(r.status_code, 201)
            # Duplicate sample_id
            self.assertEqual(client.post("/api/telemetry/radio", json=make_telemetry("h1", snr_raw=12)).status_code, 200)

            latest = client.get("/api/telemetry/latest").json()
            self.assertTrue(latest["available"])
            self.assertEqual(latest["status"], "live")
            self.assertEqual(latest["sample"]["sample_id"], "h3")
            self.assertIsNone(latest["sample"]["gps"]["latitude"])

            hist = client.get("/api/telemetry/history?limit=10").json()
            self.assertEqual([p["sample_id"] for p in hist["items"]], ["h1", "h2", "h3"])
            self.assertEqual([p["snr_quality"] for p in hist["items"]], ["bad", "medium", "good"])

            # Dashboard summary & health
            summary = client.get("/api/dashboard/summary").json()
            self.assertEqual(len(summary["snr_history"]), 3)
            self.assertTrue(summary["health"]["database_ok"])

            # Pruning enforces max_rows cleanly
            db = client.app.state.db
            for i in range(110):
                db.save_telemetry(validate_telemetry_json(json.dumps(make_telemetry(f"prune-{i:03d}"))))
            deleted = db.prune_old_telemetry(retention_hours=24, max_rows=100)
            self.assertEqual(deleted, 13)
            self.assertEqual(db.get_stats()["telemetry_samples"], 100)

    def test_websocket_persistent_telemetry_and_live_dashboard_broadcast(self):
        with self._client() as client:
            with client.websocket_connect("/ws/dashboard") as dash_ws:
                snap = dash_ws.receive_json()
                self.assertEqual(snap["type"], "snapshot")

                with client.websocket_connect("/ws/telemetry") as tel_ws:
                    # 1st valid sample on persistent socket (no ACK expected)
                    tel_ws.send_text(json.dumps(make_telemetry("ws-1", snr_raw=18.5)))
                    ev1 = dash_ws.receive_json()
                    self.assertEqual(ev1["type"], "radio_telemetry")
                    self.assertEqual(ev1["data"]["sample_id"], "ws-1")
                    self.assertEqual(ev1["data"]["fm"]["snr_quality"], "medium")

                    # Invalid payload returns validation_error WITHOUT dropping socket
                    tel_ws.send_text('{"schema_version": 99}')
                    err = tel_ws.receive_json()
                    self.assertEqual(err["type"], "validation_error")

                    # 2nd valid sample on SAME socket still succeeds
                    tel_ws.send_text(json.dumps(make_telemetry("ws-2", snr_raw=23.0)))
                    ev2 = dash_ws.receive_json()
                    self.assertEqual(ev2["type"], "radio_telemetry")
                    self.assertEqual(ev2["data"]["sample_id"], "ws-2")

                    # Ahmet POSTs weather bulletin -> live dashboard receives weather_bulletin
                    b = make_bulletin("ws-b1", forecasts=[("Trabzon", 12, 10, 12, "Yağmurlu", False)])
                    self.assertEqual(client.post("/api/telemetri", json=b).status_code, 201)
                    ev3 = dash_ws.receive_json()
                    self.assertEqual(ev3["type"], "weather_bulletin")
                    self.assertEqual(ev3["data"]["kaynak_kesit_id"], "ws-b1")

            self.assertEqual(client.get("/api/telemetry/history").json()["count"], 2)

    def test_persistence_across_restart_r5(self):
        with self._client() as client1:
            b = make_bulletin("reboot_b1", forecasts=[("Bursa", 10, 6, 10, "Parçalı Bulutlu", False)])
            self.assertEqual(client1.post("/api/telemetri", json=b).status_code, 201)
            self.assertEqual(client1.post("/api/telemetry/radio", json=make_telemetry("reboot_t1")).status_code, 201)

        # New FastAPI app instance on same SQLite file (simulating Pi reboot)
        with self._client() as client2:
            self.assertEqual(client2.get("/api/weather/latest").json()["bulletin"]["kaynak_kesit_id"], "reboot_b1")
            self.assertEqual(client2.get("/api/telemetry/latest").json()["sample"]["sample_id"], "reboot_t1")

    def test_optional_api_token_auth(self):
        with self._client(api_token="gizli-17") as client:
            b = make_bulletin("auth_01", forecasts=[("Ankara", 7, 3, 7, "Açık", False)])
            self.assertEqual(client.post("/api/telemetri", json=b).status_code, 401)
            self.assertEqual(client.post("/api/telemetri", json=b, headers={"X-API-Key": "yanlis"}).status_code, 401)
            self.assertEqual(client.post("/api/telemetri", json=b, headers={"X-API-Key": "gizli-17"}).status_code, 201)

            t = make_telemetry("auth_t1")
            self.assertEqual(
                client.post("/api/telemetry/radio", json=t, headers={"Authorization": "Bearer gizli-17"}).status_code,
                201,
            )

            # WebSocket with ?token=... succeeds; without token closes with 1008
            with self.assertRaises(Exception):
                with client.websocket_connect("/ws/telemetry"):
                    pass
            with client.websocket_connect("/ws/telemetry?token=gizli-17") as ws:
                ws.send_text(json.dumps(make_telemetry("auth_ws1")))

            # Read endpoints remain open by default for local LAN dashboard
            self.assertEqual(client.get("/api/weather/latest").status_code, 200)
            self.assertEqual(client.get("/api/health").status_code, 200)


if __name__ == "__main__":
    unittest.main()
