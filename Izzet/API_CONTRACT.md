# FM Weather Backend API Sözleşmesi — v1 (İzzet)

**Varsayılan Adres:** `http://0.0.0.0:5000` (çevrimdışı yerel ağ erişimi açık)  
**Etkileşimli Dokümantasyon:** `GET http://<BACKEND_HOST>:5000/docs` (OpenAPI: `/openapi.json`)  
**Kimlik Doğrulama:** Varsayılan kapalı (yerel ağda sıfır ayar). `.env` içinde `FM_API_TOKEN` verilirse yazma uç noktaları `?token=...`, `X-API-Key: ...` veya `Authorization: Bearer ...` ile doğrulanır.

---

## 1. Nurettin — Canlı FM / GPS Telemetri Akışı (`TELEMETRY.md` v1)

- **Birincil (Native WebSocket):** `ws://<BACKEND_HOST>:5000/ws/telemetry`
  - Aynı Pi üzerinde: `TELEMETRY_URL=ws://127.0.0.1:5000/ws/telemetry`
  - Farklı cihazda: `TELEMETRY_URL=ws://<PI_IP>:5000/ws/telemetry`
  - Token aktifse: `TELEMETRY_URL=ws://<BACKEND_HOST>:5000/ws/telemetry?token=<TOKEN>`
  - Örnek başına tek UTF-8 JSON metin çerçevesi (azami `65536` bayt), **uygulama ACK'si gerekmez**, kalıcı bağlantı desteklenir.
  - Geçersiz JSON gelirse bağlantı koparılmadan `{"type":"validation_error","errors":[...]}` döner; eksik donanım değerleri asla `0` yapılmaz (`null` korunur).
- **Yedek (HTTP POST):** `POST http://<BACKEND_HOST>:5000/api/telemetry/radio` (`201 Created`, yinelenen `sample_id` için `200 OK`, şema hatasında `422`).
- **Veri Biçimi:** `Nurettin/TELEMETRY.md` v1 şemasıyla (`schema_version: 1`, `sample_id`, `observed_at_host_utc`, `fm`, `gps`, `errors`) birebir uyumludur.

---

## 2. Ahmet — STT ve Hava Durumu Bülteni Aktarımı (R3 / R8)

- **Birincil:** `POST http://<BACKEND_HOST>:5000/api/telemetri`
  - Ahmet'in mevcut varsayılanı olan `BACKEND_API_URL=http://127.0.0.1:5000/api/telemetri` ile **sıfır değişiklikle** uyumludur.
  - Alternatif yol: `POST /api/weather/bulletins` · Veritabanına yazmadan doğrulama: `POST /api/weather/validate`
- **Yanıtlar:** `201 Created` (yeni bülten), `200 OK` (idempotent tekrar / güncelleme / geçerli şemalı `hava_durumu_anonsu_mu: false`), `422 Unprocessable Entity` (şema/sınır hatası).
- **R3 Kuralları:** `NaN`/metin/sınır dışı (`<-55` veya `>60 °C`) sıcaklıklar reddedilir; eksik sayılar `null` korunur (`0` yapılmaz) ve eksik sayı / `"bilinmiyor"` durum / ters min-max aralığında `inceleme_bayragi: true` zorunlu kılınır. Hem `Pi5STTParser.process_job` hem ham `metni_jsona_cevir` çıktıları kabul edilir.

---

## 3. Kerem — Yerel Web Ekranı API'si (R4 / R8 / R9)

CORS yerel ağ için varsayılan açıktır (`*`), Türkçe karakterler kaçışsız UTF-8 JSON döner.

| Yöntem | Uç Nokta | Açıklama |
| :--- | :--- | :--- |
| `GET` | `/api/dashboard/summary?history_limit=60` | Son bülten, şehir bazlı son durum, son FM/GPS telemetrisi, SNR geçmişi, sağlık ve eğitim uyarısı (tek istek). |
| `GET` | `/api/weather/latest` | Son bülten + `age_seconds`, `stale`, `status` (`ok`/`stale`/`unknown`), `uyari`. |
| `GET` | `/api/weather/cities` | Her şehir için en güncel tahmin (Türkçe alfabetik sıra; `?inceleme_bayragi=true\|false` opsiyonel). |
| `GET` | `/api/weather/cities/{sehir}` | Şehir son durumu + geçmiş (`?limit=25`; `İstanbul`/`Istanbul`/`istanbul` hepsi eşleşir). |
| `GET` | `/api/weather/bulletins` | Sayfalı bülten listesi (`?limit=20&offset=0&sehir=...&inceleme_bayragi=...`). |
| `GET` | `/api/weather/bulletins/{id}` | Sayısal ID veya `kaynak_kesit_id` ile tam bülten detayı. |
| `GET` | `/api/telemetry/latest` | Son FM/GPS örneği + `stale` (>10 sn), `age_seconds`, `status` (`live`/`stale`/`unknown`). |
| `GET` | `/api/telemetry/history` | Canlı SNR/RSSI grafiği için geçmiş (`?limit=120&minutes=30&order=asc\|desc`). |
| `WS`  | `/ws/dashboard` | Bağlanınca anlık `snapshot`, ardından canlı `radio_telemetry` ve `weather_bulletin` olayları. |
| `GET` | `/api/health` | SQLite durumu, boş disk MiB (`<256 MiB` uyarı), çalışma süresi, kayıt sayıları, zorunlu uyarı metni. |
