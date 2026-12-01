import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gps_time_client as client


class GpsTimeClientTest(unittest.TestCase):
    def test_parse_dumpsys_extracts_last_marker(self):
        sample = (
            "SERVICE com.fmweather.grandneo.gpstime.v09/.GpsTimeService\n"
            "  FMGPS_JSON:{\"version\":\"v09\",\"running\":true,\"time_source\":\"GPS_MONOTONIC\",\"time_is_authoritative_utc\":true}\n"
        )
        parsed = client.parse_dumpsys_output(sample)
        self.assertEqual(parsed["version"], "v09")
        self.assertTrue(parsed["running"])
        self.assertTrue(parsed["time_is_authoritative_utc"])

    def test_position_summary(self):
        self.assertIn("NO_FIX", client.format_summary({"position":{"state":"NO_FIX","valid":False}}))
        self.assertIn("41.0, 29.0", client.format_summary({"position":{"state":"VALID","valid":True,"latitude":41.0,"longitude":29.0,"accuracy_m":12,"fix_age_ms":800}}))

    def test_parse_dumpsys_missing_marker_raises(self):
        with self.assertRaises(client.GpsBridgeError):
            client.parse_dumpsys_output("nothing here")

    def test_parse_dumpsys_bad_json_raises(self):
        with self.assertRaises(client.GpsBridgeError):
            client.parse_dumpsys_output("FMGPS_JSON:{not_json")

    def test_format_summary_renders_cleanly(self):
        snap = {
            "version": "v09",
            "bridge_version": "0.9.0",
            "running": True,
            "time_estimated_utc": "2026-11-20T15:00:00.000Z",
            "time_source": "GPS_MONOTONIC",
            "time_quality": "GPS_RECENT",
            "time_is_authoritative_utc": True,
            "time_monotonic_fix_age_ms": 2500,
            "time_rtc_offset_at_fix_ms": 120,
            "satellites_visible": 9,
            "satellites_used_in_fix": 6,
            "strongest_satellite_snr_db": 34.5,
            "nmea_raw_total": 40,
            "nmea_rmc_valid": 10,
            "nmea_rmc_invalid": 0,
            "nmea_checksum_invalid": 0,
            "gps_update_interval_ms": 1000,
            "gps_interval_config_result": "DEFAULT",
            "wake_lock_held": True,
            "last_error": "",
        }
        out = client.format_summary(snap)
        self.assertIn("2026-11-20T15:00:00.000Z", out)
        self.assertIn("Yetkili UTC: EVET", out)
        self.assertIn("2.5s", out)


if __name__ == "__main__":
    unittest.main()
