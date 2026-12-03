"""Strict JSON schema validation for Ahmet's weather extraction (R3/R8) and Nurettin's FM/GPS telemetry (v1)."""
from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MIN_TEMP_C = -55.0
MAX_TEMP_C = 60.0

_TR_FOLD = str.maketrans({
    "İ": "i", "I": "i", "ı": "i", "Ç": "c", "ç": "c", "Ğ": "g", "ğ": "g",
    "Ö": "o", "ö": "o", "Ş": "s", "ş": "s", "Ü": "u", "ü": "u",
    "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u",
})
_TR_ALPHABET = {ch: idx for idx, ch in enumerate("abcçdefgğhıijklmnoöprsştuüvyz")}


def normalize_city_key(name: str) -> str:
    """Fold Turkish and ASCII variants ('İstanbul', 'Istanbul', 'istanbul') to the same lookup key."""
    return " ".join(name.strip().translate(_TR_FOLD).lower().split())


def turkish_sort_key(name: str) -> list[int]:
    lowered = name.strip().replace("İ", "i").replace("I", "ı").lower()
    return [_TR_ALPHABET.get(ch, 100 + ord(ch)) for ch in lowered]


def parse_strict_json(raw: str) -> Any:
    """Parse JSON while strictly rejecting NaN, Infinity, and -Infinity."""
    if not raw or not raw.strip():
        raise ValueError("İstek gövdesi boş olamaz.")

    def _reject_constant(token: str) -> Any:
        raise ValueError(f"Geçersiz JSON sayısal sabiti: {token}")

    return json.loads(raw, parse_constant=_reject_constant)


def _check_iso_timestamp(value: Any, *, require_tz: bool, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} geçerli ISO-8601 metin olmalıdır.")
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field_name} geçerli ISO-8601 tarih/saat değil.") from exc
    if require_tz and parsed.utcoffset() is None:
        raise ValueError(f"{field_name} saat dilimi/UTC bilgisi içermelidir.")
    return text


def _strict_bool(value: Any, field_name: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{field_name} boolean (true/false) olmalıdır.")
    return value


def _strict_optional_number(value: Any, field_name: str) -> float | None:
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{field_name} sonlu bir sayı veya null olmalıdır.")
    return float(value)


def _strict_optional_int(value: Any, field_name: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int:
        raise ValueError(f"{field_name} tam sayı (integer) veya null olmalıdır.")
    return value


def _clean_optional_str(value: Any, field_name: str, max_len: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field_name} metin veya null olmalıdır.")
    trimmed = value.strip()
    if len(trimmed) > max_len:
        raise ValueError(f"{field_name} en fazla {max_len} karakter olabilir.")
    return trimmed or None


def classify_snr(snr_raw: float | None) -> str | None:
    if snr_raw is None:
        return None
    if snr_raw < 15:
        return "bad"
    if snr_raw < 20:
        return "medium"
    return "good"


# ---------------------------------------------------------------------------
# 1. Ahmet -> Backend: Weather Extraction Contract (R3 / R8)
# ---------------------------------------------------------------------------

class PerformanceMetrics(BaseModel):
    model_config = ConfigDict(extra="ignore")
    stt_sn: float | None = None
    cikarim_sn: float | None = None
    toplam_sn: float | None = None

    @field_validator("stt_sn", "cikarim_sn", "toplam_sn", mode="before")
    @classmethod
    def _val_metric(cls, v: Any, info: Any) -> float | None:
        num = _strict_optional_number(v, f"performans.{info.field_name}")
        if num is not None and num < 0:
            raise ValueError(f"performans.{info.field_name} negatif olamaz.")
        return num


class CityForecastInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sehir: str
    sicaklik: float | None = None
    en_dusuk_sicaklik: float | None = None
    en_yuksek_sicaklik: float | None = None
    durum: str = "bilinmiyor"
    zaman: str | None = None
    kaynak_kesit_id: str | None = None
    inceleme_bayragi: bool

    @field_validator("sehir", mode="before")
    @classmethod
    def _val_sehir(cls, v: Any) -> str:
        s = _clean_optional_str(v, "sehir", 100)
        if not s:
            raise ValueError("sehir alanı zorunludur.")
        return s

    @field_validator("sicaklik", "en_dusuk_sicaklik", "en_yuksek_sicaklik", mode="before")
    @classmethod
    def _val_temp(cls, v: Any, info: Any) -> float | None:
        num = _strict_optional_number(v, info.field_name)
        if num is not None and not (MIN_TEMP_C <= num <= MAX_TEMP_C):
            raise ValueError(f"{info.field_name} fiziksel sınırlar dışında ({MIN_TEMP_C}..{MAX_TEMP_C} °C): {num}")
        return num

    @field_validator("durum", mode="before")
    @classmethod
    def _val_durum(cls, v: Any) -> str:
        s = _clean_optional_str(v, "durum", 120)
        return s or "bilinmiyor"

    @field_validator("zaman", mode="before")
    @classmethod
    def _val_zaman(cls, v: Any) -> str | None:
        return None if v is None else _check_iso_timestamp(v, require_tz=False, field_name="tahmin.zaman")

    @field_validator("kaynak_kesit_id", mode="before")
    @classmethod
    def _val_kesit(cls, v: Any) -> str | None:
        return _clean_optional_str(v, "tahmin.kaynak_kesit_id", 200)

    @field_validator("inceleme_bayragi", mode="before")
    @classmethod
    def _val_flag(cls, v: Any) -> bool:
        return _strict_bool(v, "tahmin.inceleme_bayragi")


class WeatherBulletinInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: str
    kaynak_kesit_id: str
    zaman: str
    hava_durumu_anonsu_mu: bool
    genel_ozet: str | None = None
    inceleme_bayragi: bool
    tahminler: list[CityForecastInput] = Field(max_length=200)
    job_id: str | None = None
    kaynak_istasyon: str = "bilinmiyor"
    ham_transkript: str | None = None
    performans: PerformanceMetrics | None = None

    @field_validator("schema_version", mode="before")
    @classmethod
    def _val_schema(cls, v: Any) -> str:
        if type(v) is int and v > 0:
            return f"{v}.0"
        s = _clean_optional_str(v, "schema_version", 32)
        if not s:
            raise ValueError("schema_version zorunludur (örn. '1.0').")
        return s

    @field_validator("kaynak_kesit_id", mode="before")
    @classmethod
    def _val_kesit_id(cls, v: Any) -> str:
        s = _clean_optional_str(v, "kaynak_kesit_id", 200)
        if not s:
            raise ValueError("kaynak_kesit_id zorunludur.")
        return s

    @field_validator("zaman", mode="before")
    @classmethod
    def _val_zaman(cls, v: Any) -> str:
        return _check_iso_timestamp(v, require_tz=False, field_name="zaman")

    @field_validator("hava_durumu_anonsu_mu", "inceleme_bayragi", mode="before")
    @classmethod
    def _val_bools(cls, v: Any, info: Any) -> bool:
        return _strict_bool(v, info.field_name)

    @field_validator("genel_ozet", mode="before")
    @classmethod
    def _val_ozet(cls, v: Any) -> str | None:
        return _clean_optional_str(v, "genel_ozet", 2000)

    @field_validator("job_id", mode="before")
    @classmethod
    def _val_job_id(cls, v: Any) -> str | None:
        return _clean_optional_str(v, "job_id", 200)

    @field_validator("kaynak_istasyon", mode="before")
    @classmethod
    def _val_station(cls, v: Any) -> str:
        return _clean_optional_str(v, "kaynak_istasyon", 120) or "bilinmiyor"

    @field_validator("ham_transkript", mode="before")
    @classmethod
    def _val_transcript(cls, v: Any) -> str | None:
        return _clean_optional_str(v, "ham_transkript", 20_000)

    @model_validator(mode="after")
    def _enforce_consistency_and_r3(self) -> WeatherBulletinInput:
        if not self.hava_durumu_anonsu_mu and self.tahminler:
            raise ValueError("hava_durumu_anonsu_mu false iken tahminler boş olmalıdır.")
        if self.hava_durumu_anonsu_mu and not self.tahminler and not self.genel_ozet:
            raise ValueError("hava_durumu_anonsu_mu true iken en az bir tahmin veya genel_ozet bulunmalıdır.")
        if self.job_id is None:
            self.job_id = self.kaynak_kesit_id
        return self


def validate_weather_json(raw_json: str) -> tuple[WeatherBulletinInput, list[str]]:
    """Validate weather payload and enforce R3 invariants (null preserved + inceleme_bayragi)."""
    data = parse_strict_json(raw_json)
    if not isinstance(data, dict):
        raise ValueError("Kök JSON değeri bir nesne (object) olmalıdır.")

    bulletin = WeatherBulletinInput.model_validate(data)
    notes: list[str] = []

    for idx, item in enumerate(bulletin.tahminler):
        if item.zaman is None:
            item.zaman = bulletin.zaman
        if item.kaynak_kesit_id is None:
            item.kaynak_kesit_id = bulletin.kaynak_kesit_id

        missing_data = (
            item.sicaklik is None
            or item.en_dusuk_sicaklik is None
            or item.en_yuksek_sicaklik is None
            or item.durum.lower() == "bilinmiyor"
        )
        inverted = (
            item.en_dusuk_sicaklik is not None
            and item.en_yuksek_sicaklik is not None
            and item.en_dusuk_sicaklik > item.en_yuksek_sicaklik
        )
        if inverted:
            notes.append(
                f"tahminler[{idx}] ({item.sehir}): en_dusuk_sicaklik ({item.en_dusuk_sicaklik}) > "
                f"en_yuksek_sicaklik ({item.en_yuksek_sicaklik}); inceleme bayrağı işaretlendi."
            )
        if (missing_data or inverted) and not item.inceleme_bayragi:
            item.inceleme_bayragi = True
            if missing_data:
                notes.append(f"tahminler[{idx}] ({item.sehir}): eksik veri nedeniyle inceleme_bayragi=true zorlandı (R3).")

    summary_only = bulletin.hava_durumu_anonsu_mu and not bulletin.tahminler and bool(bulletin.genel_ozet)
    if (any(t.inceleme_bayragi for t in bulletin.tahminler) or summary_only) and not bulletin.inceleme_bayragi:
        bulletin.inceleme_bayragi = True
        notes.append("R3 kuralı gereği bülten inceleme_bayragi=true yapıldı.")

    return bulletin, notes


# ---------------------------------------------------------------------------
# 2. Nurettin -> Backend: Live FM/GPS Telemetry Contract (TELEMETRY.md v1)
# ---------------------------------------------------------------------------

RdsState = Literal["FM_OFF", "DISABLED", "NOT_ARMED", "WAITING", "RECEIVING", "STALE"]
SnrQuality = Literal["bad", "medium", "good"]
TimeQuality = Literal["GNSS_FIX_TIME", "NMEA_TIME_UNVERIFIED", "HOLDOVER", "UNAVAILABLE"]
TimeSource = Literal["GPS_MONOTONIC", "NMEA_MONOTONIC", "UNAVAILABLE"]


class RdsTelemetry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    ps: str | None = None
    rt: str | None = None
    pi: int | None = None
    ecc: int | None = None

    @field_validator("ps", mode="before")
    @classmethod
    def _val_ps(cls, v: Any) -> str | None:
        return _clean_optional_str(v, "fm.rds.ps", 64)

    @field_validator("rt", mode="before")
    @classmethod
    def _val_rt(cls, v: Any) -> str | None:
        return _clean_optional_str(v, "fm.rds.rt", 256)

    @field_validator("pi", "ecc", mode="before")
    @classmethod
    def _val_ints(cls, v: Any, info: Any) -> int | None:
        return _strict_optional_int(v, f"fm.rds.{info.field_name}")


class FmTelemetry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    valid: bool
    frequency_khz: int | None = None
    snr_raw: float | None = None
    rssi_raw: float | None = None
    snr_quality: SnrQuality | None = None
    status_age_ms: float | None = None
    rds_state: RdsState | None = None
    rds: RdsTelemetry

    @field_validator("valid", mode="before")
    @classmethod
    def _val_valid(cls, v: Any) -> bool:
        return _strict_bool(v, "fm.valid")

    @field_validator("frequency_khz", mode="before")
    @classmethod
    def _val_freq(cls, v: Any) -> int | None:
        val = _strict_optional_int(v, "fm.frequency_khz")
        if val is not None and not (87500 <= val <= 108000):
            raise ValueError(f"fm.frequency_khz 87500..108000 kHz aralığında olmalıdır (gelen: {val}).")
        return val

    @field_validator("snr_raw", "rssi_raw", "status_age_ms", mode="before")
    @classmethod
    def _val_nums(cls, v: Any, info: Any) -> float | None:
        val = _strict_optional_number(v, f"fm.{info.field_name}")
        if info.field_name == "status_age_ms" and val is not None and val < 0:
            raise ValueError("fm.status_age_ms negatif olamaz.")
        return val

    @model_validator(mode="after")
    def _check_fm_rules(self) -> FmTelemetry:
        if not self.valid and (self.frequency_khz is not None or self.snr_raw is not None or self.rssi_raw is not None):
            raise ValueError("fm.valid false iken frequency_khz, snr_raw ve rssi_raw null olmalıdır.")
        expected = classify_snr(self.snr_raw)
        if self.snr_raw is not None and self.snr_quality is None:
            self.snr_quality = expected  # type: ignore[assignment]
        elif self.snr_quality != expected:
            raise ValueError(f"fm.snr_quality ({self.snr_quality}) snr_raw ({self.snr_raw}) ile uyuşmuyor (beklenen: {expected}).")
        return self


class GpsTelemetry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    position_valid: bool
    latitude: float | None = None
    longitude: float | None = None
    accuracy_m: float | None = None
    fix_age_ms: float | None = None
    time_estimated_utc: str | None = None
    time_quality: TimeQuality | None = None
    time_estimate_usable: bool
    time_source: TimeSource | None = None
    time_anchor_origin: str | None = None
    time_is_authoritative_utc: bool
    time_accuracy_bound_ms: float | None = None
    time_last_verified_sync_age_ms: float | None = None

    @field_validator("position_valid", "time_estimate_usable", "time_is_authoritative_utc", mode="before")
    @classmethod
    def _val_bools(cls, v: Any, info: Any) -> bool:
        return _strict_bool(v, f"gps.{info.field_name}")

    @field_validator(
        "latitude", "longitude", "accuracy_m", "fix_age_ms",
        "time_accuracy_bound_ms", "time_last_verified_sync_age_ms",
        mode="before",
    )
    @classmethod
    def _val_nums(cls, v: Any, info: Any) -> float | None:
        return _strict_optional_number(v, f"gps.{info.field_name}")

    @field_validator("time_estimated_utc", mode="before")
    @classmethod
    def _val_time(cls, v: Any) -> str | None:
        return None if v is None else _check_iso_timestamp(v, require_tz=True, field_name="gps.time_estimated_utc")

    @field_validator("time_anchor_origin", mode="before")
    @classmethod
    def _val_origin(cls, v: Any) -> str | None:
        return _clean_optional_str(v, "gps.time_anchor_origin", 64)

    @model_validator(mode="after")
    def _check_gps_rules(self) -> GpsTelemetry:
        if self.latitude is not None and not (-90 <= self.latitude <= 90):
            raise ValueError("gps.latitude -90..90 aralığında olmalıdır.")
        if self.longitude is not None and not (-180 <= self.longitude <= 180):
            raise ValueError("gps.longitude -180..180 aralığında olmalıdır.")
        if self.accuracy_m is not None and self.accuracy_m <= 0:
            raise ValueError("gps.accuracy_m pozitif olmalıdır.")
        if self.fix_age_ms is not None and self.fix_age_ms < 0:
            raise ValueError("gps.fix_age_ms negatif olamaz.")

        pos_fields = (self.latitude, self.longitude, self.accuracy_m, self.fix_age_ms)
        if self.position_valid and any(x is None for x in pos_fields):
            raise ValueError("gps.position_valid true iken konum alanları dolu olmalıdır.")
        if not self.position_valid and any(x is not None for x in pos_fields):
            raise ValueError("gps.position_valid false iken konum alanları null olmalıdır.")

        if self.time_estimate_usable and self.time_estimated_utc is None:
            raise ValueError("gps.time_estimate_usable true iken time_estimated_utc null olamaz.")
        if not self.time_estimate_usable and self.time_estimated_utc is not None:
            raise ValueError("gps.time_estimate_usable false iken time_estimated_utc null olmalıdır.")
        return self


class RadioTelemetryInput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    schema_version: int
    sample_id: str
    observed_at_host_utc: str
    fm: FmTelemetry
    gps: GpsTelemetry
    errors: dict[str, str]

    @field_validator("schema_version", mode="before")
    @classmethod
    def _val_version(cls, v: Any) -> int:
        if type(v) is not int or v != 1:
            raise ValueError("schema_version tam sayı 1 olmalıdır.")
        return v

    @field_validator("sample_id", mode="before")
    @classmethod
    def _val_sample_id(cls, v: Any) -> str:
        s = _clean_optional_str(v, "sample_id", 128)
        if not s:
            raise ValueError("sample_id zorunludur.")
        return s

    @field_validator("observed_at_host_utc", mode="before")
    @classmethod
    def _val_observed(cls, v: Any) -> str:
        return _check_iso_timestamp(v, require_tz=True, field_name="observed_at_host_utc")

    @field_validator("errors", mode="before")
    @classmethod
    def _val_errors(cls, v: Any) -> dict[str, str]:
        if not isinstance(v, dict) or not all(isinstance(k, str) and isinstance(val, str) for k, val in v.items()):
            raise ValueError("errors alanı string anahtar/değer içeren bir nesne ({}) olmalıdır.")
        return v


def validate_telemetry_json(raw_json: str) -> RadioTelemetryInput:
    """Validate Nurettin's TELEMETRY.md v1 JSON payload."""
    data = parse_strict_json(raw_json)
    if not isinstance(data, dict):
        raise ValueError("Telemetri kök değeri JSON nesnesi olmalıdır.")
    return RadioTelemetryInput.model_validate(data)
