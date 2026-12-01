#!/usr/bin/env python3
"""Stdlib-only ADB client for Grand Neo GPS Time Bridge v10 (Windows & Raspberry Pi)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from typing import Any, Dict, Optional

DEFAULT_PACKAGE = "com.fmweather.grandneo.gpstime.v10"
SERVICE_COMPONENT = "{pkg}/.GpsTimeService"
MARKER = "FMGPS_JSON:"


class GpsBridgeError(RuntimeError):
    pass


def parse_dumpsys_output(stdout: str) -> Dict[str, Any]:
    """Extract and parse the last FMGPS_JSON payload from dumpsys output."""
    found: Optional[str] = None
    for line in stdout.splitlines():
        idx = line.find(MARKER)
        if idx >= 0:
            found = line[idx + len(MARKER):].strip()
    if not found:
        raise GpsBridgeError("dumpsys çıktısında FMGPS_JSON satırı bulunamadı (servis çalışmıyor olabilir).")
    try:
        data = json.loads(found)
    except json.JSONDecodeError as exc:
        raise GpsBridgeError(f"FMGPS_JSON ayrıştırılamadı: {exc}") from exc
    if not isinstance(data, dict):
        raise GpsBridgeError("FMGPS_JSON beklenen JSON nesnesi değil.")
    return data


class GpsBridgeClient:
    def __init__(self, adb: str = "adb", serial: Optional[str] = None, package: str = DEFAULT_PACKAGE, timeout_s: float = 15.0):
        self.adb = adb
        self.serial = serial
        self.package = package
        self.timeout_s = timeout_s

    def _cmd(self, *args: str) -> list[str]:
        base = [self.adb]
        if self.serial:
            base.extend(["-s", self.serial])
        base.extend(args)
        return base

    def _run(self, *args: str) -> str:
        proc = subprocess.run(
            self._cmd(*args),
            capture_output=True,
            text=True,
            timeout=self.timeout_s,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise GpsBridgeError(f"ADB komutu başarısız ({proc.returncode}): {detail}")
        return proc.stdout

    def send_action(self, action: str, request_id: str, sequence: int = 1, interval_ms: Optional[int] = None) -> str:
        component = SERVICE_COMPONENT.format(pkg=self.package)
        args = [
            "shell", "am", "startservice", "--user", "0",
            "-n", component,
            "--es", "action", action,
            "--es", "request_id", request_id,
            "--ei", "sequence", str(sequence),
        ]
        if interval_ms is not None:
            args.extend(["--el", "interval_ms", str(interval_ms)])
        return self._run(*args)

    def read_snapshot(self) -> Dict[str, Any]:
        component = SERVICE_COMPONENT.format(pkg=self.package)
        out = self._run("shell", "dumpsys", "activity", "service", component)
        return parse_dumpsys_output(out)


def format_summary(snap: Dict[str, Any]) -> str:
    auth = "EVET" if snap.get("time_is_authoritative_utc") else "HAYIR"
    age = snap.get("time_monotonic_fix_age_ms")
    age_s = f"{age / 1000.0:.1f}s" if isinstance(age, (int, float)) else "--"
    lines = [
        f"Surum      : {snap.get('version')} ({snap.get('bridge_version', '-')}) | Calisiyor: {snap.get('running')}",
        f"Zaman      : {snap.get('time_estimated_utc') or '--'} | Kaynak: {snap.get('time_source')} ({snap.get('time_quality')})",
        f"Yetkili UTC: {auth} | Fix yasi: {age_s} | Rollover: {snap.get('time_rollover_weeks')} hafta | NMEA gozlem yasi: {snap.get('time_nmea_observation_age_ms')} ms",
        f"Uydular    : {snap.get('satellites_visible', 0)} gorunur / {snap.get('satellites_used_in_fix', 0)} fix | Max SNR: {snap.get('strongest_satellite_snr_db', 0)}",
        f"NMEA       : toplam={snap.get('nmea_raw_total', 0)} rmc_ok={snap.get('nmea_rmc_valid', 0)} rmc_bad={snap.get('nmea_rmc_invalid', 0)} csum_bad={snap.get('nmea_checksum_invalid', 0)}",
        f"Aralik/Guc : {snap.get('gps_update_interval_ms')} ms ({snap.get('gps_interval_config_result')}) | WakeLock: {snap.get('wake_lock_held')}",
    ]
    pos = snap.get("position") or {}
    if pos.get("valid") is True:
        lines.append(f"Konum      : {pos.get('latitude')}, {pos.get('longitude')} | dogruluk={pos.get('accuracy_m')} m | yas={pos.get('fix_age_ms')} ms")
    else:
        lines.append(f"Konum      : {pos.get('state', 'UNAVAILABLE')}")
    if snap.get("last_error"):
        lines.append(f"Son Hata   : {snap.get('last_error')}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Grand Neo GPS Time Bridge v10 ADB istemcisi")
    p.add_argument("--adb", default="adb", help="adb ikili yolu")
    p.add_argument("--serial", default=None, help="ADB cihaz seri numarasi")
    p.add_argument("--package", default=DEFAULT_PACKAGE, help="Android paket adi")
    p.add_argument("--json", action="store_true", help="Ham JSON ciktisi ver")

    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("start", help="GPS servisini baslat ve durumu oku")
    sub.add_parser("stop", help="GPS servisini durdur")
    sub.add_parser("status", help="Guncel FMGPS_JSON durumunu oku")

    cfg = sub.add_parser("configure", help="GPS guncelleme araligini degistir (1000-3600000 ms)")
    cfg.add_argument("--interval-ms", type=int, required=True, help="Milisaniye cinsinden aralik")

    w = sub.add_parser("watch", help="Durumu periyodik olarak izle")
    w.add_argument("--interval", type=float, default=2.0, help="Sorgu araligi (saniye)")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    client = GpsBridgeClient(adb=args.adb, serial=args.serial, package=args.package)
    req_id = f"cli_{args.cmd}_{int(time.time())}"

    try:
        if args.cmd == "start":
            client.send_action("start", req_id, 1)
            time.sleep(0.5)
            snap = client.read_snapshot()
        elif args.cmd == "stop":
            client.send_action("stop", req_id, 1)
            print("GPS Time Bridge durduruldu.")
            return 0
        elif args.cmd == "configure":
            if not (1000 <= args.interval_ms <= 3600000):
                raise GpsBridgeError("interval-ms 1000 ile 3600000 arasinda olmalidir.")
            client.send_action("configure", req_id, 1, interval_ms=args.interval_ms)
            time.sleep(0.3)
            snap = client.read_snapshot()
        elif args.cmd == "status":
            snap = client.read_snapshot()
        elif args.cmd == "watch":
            while True:
                snap = client.read_snapshot()
                if args.json:
                    print(json.dumps(snap, ensure_ascii=False))
                else:
                    print(format_summary(snap))
                    print("-" * 50)
                sys.stdout.flush()
                time.sleep(max(0.5, args.interval))
        else:
            raise GpsBridgeError(f"Bilinmeyen komut: {args.cmd}")

        if args.json:
            print(json.dumps(snap, ensure_ascii=False, indent=2))
        else:
            print(format_summary(snap))
        return 0
    except KeyboardInterrupt:
        return 0
    except GpsBridgeError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
