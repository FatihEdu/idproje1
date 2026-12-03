# FM Weather Local Backend API (İzzet)

**Disiplinlerarası Tasarım Projesi — Takım 17 (FM Hava Durumu Ekibi)**  
**Görev (F6 / R3, R4, R5, R6, R8, R9):** Yerel JSON doğrulama, SQLite kalıcı kayıt, yerel REST + WebSocket API.

**FastAPI + Pydantic v2 + SQLite (`WAL` + `PRAGMA synchronous=FULL`)** ile geliştirilmiştir; tamamen çevrimdışı çalışır ve Raspberry Pi'de Python `venv` + `systemd` servisi olarak açılışta otomatik başlar.

## Veri Akışı

```text
Nurettin (Pi FM/GPS) ── WS /ws/telemetry ─────────┐
  (yedek: POST /api/telemetry/radio)              │
                                                  ▼
Ahmet (Pi STT/Parser) ─ POST /api/telemetri ──► [FastAPI Backend :5000] ──► SQLite (data/fm_weather.db)
  (alias: POST /api/weather/bulletins)            │
                                                  ├──► REST /api/dashboard/summary, /api/weather/*, /api/telemetry/*
                                                  └──► WS   /ws/dashboard (Kerem Web Ekranı canlı yayın)
```

Tüm uç nokta ve JSON sözleşmeleri: [`API_CONTRACT.md`](API_CONTRACT.md)

## Dizin Yapısı

- `app/config.py` — Ortam değişkenleri (`.env`), eşikler ve zorunlu eğitim prototipi uyarısı.
- `app/schemas.py` — Ahmet (R3/R8) ve Nurettin (`TELEMETRY.md` v1) için katı Pydantic doğrulayıcıları + Türkçe şehir normalizasyonu.
- `app/database.py` — Atomik SQLite (`WAL` + `synchronous=FULL`) bülten/tahmin/telemetri deposu ve otomatik budama.
- `app/main.py` — FastAPI REST + native WebSocket (`/ws/telemetry`, `/ws/dashboard`) sunucusu, CORS, opsiyonel token koruması ve `/api/health`.
- `tests/test_backend.py` — R3 20/20 kabul, `TELEMETRY.md` v1, R5 yeniden başlatma kalıcılığı, budama, HTTP, WebSocket ve token testleri.
- `fm-weather-backend.service` & `install.sh` — Raspberry Pi `systemd` kurulum dosyaları (R5).

## Kurulum ve Çalıştırma (Windows / Linux)

```bash
cd Izzet
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# Linux:   source .venv/bin/activate
python -m pip install -r requirements.txt

# Testleri çalıştır
python -m unittest discover -s tests -v
# veya: python -m pytest -q

# Sunucuyu başlat (http://0.0.0.0:5000)
python -m app.main
```

Kontrol adresleri:
- Sağlık: `http://127.0.0.1:5000/api/health`
- Swagger UI: `http://127.0.0.1:5000/docs`

## Raspberry Pi `systemd` Kurulumu (R5)

```bash
cd Izzet
sudo bash install.sh
```

Servis `/opt/fm-weather-backend` altında Python `venv` ile kurulur ve yeniden başlatmalarda otomatik başlar (`systemctl enable --now fm-weather-backend.service`).

## Geliştirici

**İzzet Buğra Kandemir** — Bilgisayar Mühendisliği (CE) — Yerel API, SQLite, Veri Doğrulama
