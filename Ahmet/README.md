# FM Weather Telemetry — Offline Turkish STT & Extraction Engine

Raspberry Pi 5 üzerinde tamamen çevrimdışı (`HF_HUB_OFFLINE=1`) çalışan, FM radyo yayın kesitlerinden hava durumu bültenlerini tespit edip yapılandırılmış JSON telemetrisine dönüştüren modüler servis katmanı.

## Dizin Yapısı

- `src/stt_engine.py`: `sherpa-onnx` tabanlı Türkçe konuşma tanıma ve iş sözleşmesi (`process_job`) yürütücüsü.
- `src/weather_parser.py`: Harici sözlük tabanlı il, sıcaklık ve hava durumu ayrıştırıcı (R3/R8 şema uyumlu).
- `src/telemetry_worker.py`: `/dev/shm` RAM kuyruğunu izleyen ve yerel REST API katmanına veri aktaran arka plan işçisi.
- `db/`: Şehir fonetik eşleşmeleri (`cities_tr.json`), meteoroloji terimleri (`weather_lexicon.json`), gürültü filtreleri (`noise_filters.json`) ve sayı tabloları (`number_words.json`).
- `systemd/fm-telemetri.service`: Sistem açılışında otomatik başlatma servis tanımı (R5).
- `tests/test_acceptance.py`: R1–R6 kabul ölçütleri ve kaynak kullanım doğrulama paketi.

## Doğrulama Özeti (R1–R6)

| Kriter | Hedef | Ölçülen Değer |
| :--- | :--- | :--- |
| **R1 — Bülten Yakalama** | >= %80 | **%100.0 (20/20)** |
| **R2 — Şehir-Sıcaklık Eşleşmesi** | >= %80 | **%95.1 (39/41)** |
| **R3 — Şema Geçerliliği** | %100 | **20/20 (%100)** |
| **R6 — Tepe RAM Kullanımı** | < 4096 MB | **199.0 MB** |
| **R6 — Uçtan Uca Süre** | Sonraki yayından önce | **0.141 sn** |
