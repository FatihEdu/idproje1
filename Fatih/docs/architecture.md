# Teknik mimari ve donanım sözleşmesi

[← Android köprüleri](../README.md) · [ADB komutları](adb-guide.md) · [Derleme ve yayınlama](build-and-release.md) · [Terimler sözlüğü](glossary.md)

Bu belge FM 0.7.8 ve GPS 0.10.0 kaynaklarına dayanır. Tasarım hedefleri, uygulanan özellikler ve fiziksel olarak doğrulanan davranışlar birbirinden ayrılır. Komutların kullanım örnekleri ADB rehberinde, ayrıntılı bileşen sözleşmeleri [FM](../android/fm/README.md) ve [GPS](../android/gps/README.md) belgelerindedir.

## Katmanlar ve güven sınırı

ADB (Android Debug Bridge), bilgisayarın Android cihazına komut iletmesini ve port yönlendirmesi yapmasını sağlayan araçtır. Kontrol kanalında Android servisine istek gönderilir, JSON (JavaScript Object Notation) biçiminde durum okunur. Binder, Android süreçleri arasındaki IPC (Inter-Process Communication) mekanizmasıdır. Foreground service, bildirimi olan uzun süreli servis; partial wake lock ise ekranı açık tutmadan işlemcinin uyumasını sınırlandıran kilittir.

```mermaid
flowchart TB
    H[Pi kontrol servisi] -->|am startservice| S[Android foreground service]
    S -->|dumpsys JSON| H
    S --> W[HandlerThread / donanım işlemleri]
    W --> B[Üretici Binder veya LocationManager]
    B --> C[Callback]
    C --> W
    W --> J[Durum / olay günlüğü]
    J --> S
    W --> A[FM AudioRecord]
    A --> Q[PCM kuyruğu]
    Q --> T[Loopback TCP]
    T -->|ADB forward| H
```

Şema iki köprünün ortak kontrol yaklaşımını gösterir; PCM ve SQLite RDS günlüğü yalnız FM tarafındadır. İki servis ayrı APK/process ve paket kimliğine sahiptir. `onBind` üzerinden genel erişimli bir uygulama API'si yerine manifestte DUMP izniyle korunan servis komutları kullanılır. Android ActivityManager, `dumpsys` yetkisini kontrol eder. ADB yetkisi verilen host güvenilen taraftır. Root yetkisi verilmez; bu durum USB debugging'in güvenlik etkisini ortadan kaldırmaz.

- `DebugActivity`: ekran açıldığında tanılama ve manuel işlemler. Sürekli kullanıcı etkileşimi ana kullanım yolu değildir.
- Foreground notification ve partial wake lock kullanımı ekran kapalı çalışmayı destekler. Her iki serviste wake lock 90 s timeout ve 30 s yenileme mantığı bulunur; işletim sistemi, batarya, USB ve donanım arızalarını önleme garantisi yoktur.
- Host komutları tek sahip tarafından sırayla gönderilmeli; diğer uygulamalar ve aynı anda çalışan tanılama istemcileri donanımı değiştirmemeli.
- Komut kabulü ile fiziksel durum ayrı doğrulanır. FM yanıt listesi 64, GPS yanıt listesi 16 kayıtla sınırlıdır; request ID yeniden kullanılmamalıdır. FM'in bellekteki tekrar denetimi kalıcı exactly-once işleme garantisi değildir.

## FM donanım katmanı

### Sınıflar ve sorumluluklar

| Sınıf | Sorumluluk |
| --- | --- |
| `FmService` | ADB komutları, seri worker, snapshot, servis yaşam döngüsü, istenen ayarlar, olay ve dijital ses yönetimi. |
| `SamsungFm` | FMPlayer Binder keşfi, interface descriptor, transaction ve listener; binder death takibi. |
| `SamsungAudio` | Samsung audio policy/stream volume ve HAL mute ayarı. |
| `RadioStartup`, `RadioAudio`, `VolumeControl` | Başlatma, ses yönlendirme ve ses seviyesi mantığının test edilebilir ayrımı. |
| `FrequencyInput` | UI frekans girdisi. |
| `RdsControl`, `RdsState` | RDS yeniden kurma, callback kabulü, frekans ve yaş bilgileri. |
| `EventJournal` | SQLite tabanlı sınırlı olay günlüğü ve ACK ile silme. |
| `DigitalAudio`, `PcmQueue` | PCM yakalama, ağ tüketicisi, tampon, sayaçlar, stop/cleanup. |
| `RecordingFile` | WAV dosyası, tamamlanma ve adlandırma. |
| `StatusObservation`, `LiveReading`, `Json` | Gözlem yaşı, canlı durum ve JSON yardımcıları. |
| `DebugActivity` | Kullanıcı arayüzü, manuel kayıt ve tanılama. |

Kaynak: [`bridge07/`](../android/fm/android/fm-bridge/app/src/main/java/com/fmweather/grandneo/bridge07/).

### Cihaz bağımlılığı ve Binder

Binder çağrısında interface descriptor hangi arayüzün kullanıldığını, transaction kodu hangi işlemin istendiğini belirler. Reflection, sınıf/metotlara çalışma anında isimle erişim yöntemidir. Callback, sistemin olay olduğunda çağırdığı uygulama metodudur. HAL (Hardware Abstraction Layer), ses altyapısının üretici donanımıyla konuştuğu soyutlama katmanıdır; bizim kodumuz HAL sürücüsü değildir.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/samsung-binder-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/samsung-binder.svg">
  <img alt="Samsung FM Binder erişimi ve callback yolu" src="assets/samsung-binder.svg">
</picture>

`FmService.supported()` modelin tam olarak `GT-I9060` ve SDK'nın 17 olmasını denetler. API seviyesi tek başına yeterli değildir. Cihazın özel `FMPlayer` servisi reflection ile `android.os.ServiceManager.getService` üzerinden bulunur. Interface descriptor `com.samsung.media.fmradio.internal.IFMPlayer` ile karşılaştırılır; callback descriptor `com.samsung.media.fmradio.internal.IFMEventListener` kullanılır. Bu sözleşme kararlı bir genel Android API'si değildir.

| İşlem | IFMPlayer transaction kodu | Beklenen kontrol |
| --- | --- | --- |
| Listener ekle / kaldır | 1 / 2 | Kayıt durumu |
| Frekans ayarla / oku | 3 / 10 | Hedef kHz ile eşleşme |
| FM aç / kapat / açık mı | 4 / 5 / 6 | Donanım bayrağı readback |
| RDS aç / kapat / oku | 18 / 19 / 28 | RDS bayrağı readback |
| AF aç / kapat / oku / iptal | 23 / 24 / 29 / 30 | Aç/kapa bayrağı; iptal isteği, gerçek geçiş kanıtı değil |
| Ses seviyesi ayarla / oku / maksimum | 34 / 36 / 41 | Ham seviye değerleri |
| Kulaklık / hoparlör isteği | 37 / 39 | Donanım gözlemi / route isteği |
| RSSI / SNR | 44 / 45 | Ham değerler; fiziksel dBm/dB kalibrasyonu yok |

`SamsungAudio` ayrıca `android.media.IAudioService` 70/71 işlemlerini ve FM stream 10'u kullanır. HAL `fm_radio_mute` parametresi sıfır ses veya `all_sound_off` tercihini koruyacak şekilde ayarlanır. Route isteği ve policy readback, fiziksel ses çıkışını doğrulamaz. Binder ölümü gözlemi geçersiz kılar ve dijital ses kapanışını başlatır; otomatik sınırsız retry önerilmez.

### RDS ve AF durum modeli

RDS (Radio Data System), FM yayınındaki sayısal yan veriyi taşır. PS istasyon adı, RT yayın metni, PI program kimliği, ECC genişletilmiş ülke kodu, RT+ metin etiketleri, AF alternatif frekanslar ve CT saat/tarih bilgisidir. Tam adları ve kullanım sınırları [sözlükte](glossary.md#radyo-ve-rds) yer alır.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fm-state-machine-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fm-state-machine.svg">
  <img alt="RDS canlı durumunun öncelikli koşullarla sınıflandırılması" src="assets/fm-state-machine.svg">
</picture>

RDS istenen tercih, gerçek donanım bayrağı, listener ve callback kabul durumu birbirinden ayrılır. FM kapalıyken tercih saklanır. Start/restore, tune ve rds_on sırasında gerektiğinde OFF→ON çevrimi, listener ve readback yapılır. Başarısız işlemler veri kabul kapısını kapatır. Gecikmiş lifecycle callback'leri kabul kapısını değiştirmez.

| `fm.rds_reception_state` | Yorum |
| --- | --- |
| `FM_OFF` | FM kapalı |
| `DISABLED` | RDS donanım bayrağı kapalı |
| `NOT_ARMED` | Canlı veriyi kabul koşulları sağlanmıyor |
| `WAITING` | Kabul kapısı açık, henüz kabul edilmiş callback yok |
| `RECEIVING` | Son kabul edilmiş callback en fazla 15 s yaşında |
| `STALE` | Son kabul edilmiş callback 15 s'den eski |

STALE eşiği bir heuristiktir; RDS'yi sürekli almayı veya tüm grupların dekode edildiğini kanıtlamaz. PS ve RT ayrı yaşlara sahiptir. PS/RT callback frekansı uyuşmuyorsa canlı durum güncellenmez. Tune veya reset eski canlı veriyi geçersiz kılar; journal olayları tutulur. RT+ altı ham int; PI/ECC ve RT+ callback'leri frekans taşımadığından tek başına istasyon doğrulaması değildir. `af_received_frequency_khz` tek frekans gözlemidir, AF listesi değildir. AF etkinleştirme öncesinde FM/RDS açık ve kabul kapısı hazır olmalıdır; tune/reset sonrası AF tekrar sorgulanır. CT, ham RDS blokları ve tam AF listesi desteklenmez.

### Kalıcı olay günlüğü

Journal, olayların son durumdan bağımsız olarak saklandığı günlüktür. SQLite yerel ilişkisel veritabanıdır; transaction bir grup veritabanı işlemini birlikte tamamlamak veya geri almak için kullanılır. ACK (Acknowledgment), host olayları kalıcı olarak kaydettikten sonra telefona gönderdiği silme onayıdır. UUID (Universally Unique Identifier) olayları tekrar alındıklarında tanımak için kullanılır.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/rds-event-lifecycle-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/rds-event-lifecycle.svg">
  <img alt="RDS olay kuyruğu, Pi kalıcı kaydı ve ACK sırası" src="assets/rds-event-lifecycle.svg">
</picture>

`events.db` SQLite veritabanında `events(seq INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT)` ve overflow sayacı tutulur. Transaction ve `PRAGMA synchronous=FULL` kullanılır. En fazla 10.000 onaylanmamış olay, sayfa başına 128 kayıt; dolunca eski onaylanmamış kayıtlar silinmez, yeni olay düşürülür ve overflow artar. Worker öncesi callback bekleme sayısı da 256 ile sınırlıdır (`callback_queue_drops`).

Olay zarfında `event_id` (UUID), `seq`, `kind`, `session_id`, `wall_time_ms`, `monotonic_ms`, `time_source=UNVERIFIED`, `payload` vardır. Host önce sayfanın tamamını kalıcı transaction ile kaydeder ve `event_id` ile tekrarları ayıklar. Sonra en yüksek kaydedilmiş `seq` değerini ACK eder; bu işlem o seq dahil tüm eski kayıtları siler. Kısmi/başarısız DB işlemi ACK edilmez. Telefon wall time bağımsız UTC kaynağı değildir. Güç kesintisi veya depolama arızasında kesin kayıpsızlık iddiası yoktur.

## FMP1 ses protokolü

**FMP1 (FM Packet Protocol v1)**, bu projeye ait uygulama seviyesinde ikili ses protokolüdür. Android `AudioRecord` arayüzü ile Samsung FM_RX (9) kaynağından PCM (Pulse Code Modulation) okunur. PCM, sesin sıkıştırılmamış örnekleridir. Uygulama aynı örnekleri WAV dosyasına yazabilir veya ayrı bir kuyruk ve TCP soketi üzerinden aktarabilir. Linux'ta dosya ve soket FD (file descriptor) ile temsil edilir; Java kodu `AudioRecord`'a FD vermek yerine PCM'yi okuyup sokete yazar. Zero-copy değildir.

ADB (Android Debug Bridge) `forward` komutuyla host portunu cihaz portuna yönlendirir; USB bağlantısında TCP akışının byte'ları bu tünelden geçer. FMP1, bu akış üzerinde blok sınırlarını ve örnek sıra bilgisini tanımlar. TCP paketlerinin sınırları FMP1 blok sınırları değildir. Protokol bir codec, USB Audio Class aygıtı veya Samsung standardı değildir. [Sözlük: ses ve taşıma](glossary.md#ses-ve-taşıma).

### Taşıma

Handshake (el sıkışması), veri akışı başlamadan token (oturum erişim anahtarı) ve session ID (oturum kimliği) üzerinden doğru oturumun doğrulanmasıdır. Loopback, cihazın kendi `127.0.0.1` adresidir. LF (Line Feed) tek satır sonu byte'ı `0x0A`'dır.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fmp1-handshake-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fmp1-handshake.svg">
  <img alt="FMP1 komut, ADB forward ve TCP handshake sırası" src="assets/fmp1-handshake.svg">
</picture>

1. FM açıkken `audio_stream_start` komutunu gönder ve eşleşen ACK'yi doğrula. `digital_audio` RUNNING/stream, session, format, port ve token kontrolü yap.
2. `adb -s SERIAL forward tcp:0 tcp:DEVICE_PORT` ile dinamik host portu al. Cihaz sunucusu `127.0.0.1` üzerinde dinler.
3. Host `127.0.0.1:HOST_PORT` adresine bağlanır, 32 küçük hex karakterlik token ve LF gönderir. Sunucu `FMP1 SESSION_ID\n` ile cevap verir. Bir seferde tek ağ tüketicisi kullanılır.
4. Her blok 12 byte başlık ve PCM payload içerir. TCP parçalanabileceği için exact-read gerekir. Token veya portu herkese açık log/dashboard'a aktarma.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fmp1-packet-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fmp1-packet.svg">
  <img alt="FMP1 12 byte binary başlığı ve PCM payload" src="assets/fmp1-packet.svg">
</picture>

| Offset | Boyut | Kodlama | Alan |
| --- | --- | --- | --- |
| 0 | 8 byte | signed big-endian int64 | `first_frame` |
| 8 | 4 byte | unsigned big-endian int32 | `payload_bytes` |
| 12 | 4–8192 byte | signed little-endian int16, interleaved stereo | PCM |

Big-endian, çok byte'lı bir sayının en anlamlı byte'ının önce; little-endian ise en az anlamlı byte'ının önce gönderilmesidir. Başlık big-endian, PCM örnekleri little-endian kodlanır. Başlık Python'da `struct.Struct('!qI')`. Payload 4 byte'ın katı olmalı; negatif veya geriye giden frame indeksi reddedilmeli. PCM örnekleme 44.100 Hz, 2 kanal, 16 bit. Bir frame iki örnektir (L/R); 176.400 byte/s. Bir blok en çok 2048 frame / yaklaşık 46,4 ms. 32 tam blok yaklaşık 1,49 s kapasite; gerçek blok boyutu daha küçük olabilir.

```text
expected_next = first_frame + payload_bytes / 4
next_gap = next_first_frame - expected_next
```

İlk blok sıfırdan başlamayabilir; bağlantı öncesi kayıp ayrı değerlendirilir. Negatif fark sıra hatası, pozitif fark alıcı açısından eksik frame'dir. Session değişince sayaç sürekliliği varsayılmaz. FMP1 v1 örnek başına UTC timestamp taşımaz. Segment metadata zamanı ayrı kaynaktan ve belirsizliğiyle ilişkilendirilmelidir.

### Ses yakalama, tampon ve sağlık

Capture thread ses örneklerini okuyan iş parçacığı, sink thread ise onları sokete yazan ayrı iş parçacığıdır. Buffer (tampon) hız farkını karşılayan sınırlı bellektir; drop-oldest politikası dolu tamponda en eski bloğu düşürür. Bu tercih gecikmenin sınırsız büyümesini önlerken ses kaybı yaratabilir.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/pcm-buffer-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/pcm-buffer.svg">
  <img alt="PCM üretimi, drop-oldest tampon ve frame sayaçları" src="assets/pcm-buffer.svg">
</picture>

`DigitalAudio`, kaynak 9 (FM_RX) ile `AudioRecord` açar. Capture thread PCM üretir; stream modunda ayrı sink thread TCP'ye yazar. `PcmQueue` dolduğunda en eski blok düşürülür. Bağlı tüketici yokken ses birikmez. Tek başına TCP yazımının tamamlanması alıcı ACK'si değildir.

```text
captured_frames = handed_to_sink_frames + dropped_frames
                + no_sink_frames + queued_frames + in_flight_frames
```

Bu muhasebe host'ta alınan frame sayısıyla birlikte değerlendirilir; AudioRecord/native katman kayıplarını kesin ölçmez. Durumlar IDLE, STARTING, RUNNING, STALLED, STOPPING, STOPPED, ERROR; yaklaşık 5 s yeni capture okuması olmaması STALLED göstergesidir. `cleanup_unconfirmed=true` veya STOP_UNCONFIRMED ise eski thread'lerin kapanması doğrulanmadan yeni oturum açma. Kendi forward'ını kaldır, başka istemcilerin forward'ına dokunma.

Referans [`fm_stream.py`](../android/fm/fm_stream.py) 5–3600 s süre, socket handshake, format ve gap denetimi, WAV/JSON raporu sağlar; ses içeriğini dinleyerek doğrulamaz. Süre sınırı host tanılama istemcisine aittir, FMP1 protokol limiti değildir. Üretim tarafında pencereleme, dosya rotasyonu, depolama sınırı ve başarısız segment politikası ayrıca uygulanmalıdır.

### Telefon tarafında WAV

Yerel kayıt ve stream aynı anda açılamaz (`DIGITAL_MODE_BUSY`). Kayıt `Music/FMWeather/` altında, PCM16 stereo 44.1 kHz WAV'dır. Normal stop sonrası WAV başlığı tamamlanır, fsync yapılır, dosya ismi onayı beklenir (`.pending-`). Tamamlanabilen hatalı kayıt `.partial-`; başlık/yazma/ani kapanış sonucu tamamlanamayanlar `.incomplete-*.part` olabilir. Varsayılan ad, doğrulanmamış telefon yerel saati, UUID ve sayaç içerir. Üzerine yazılmaz. Standart RIFF yaklaşık 4 GiB sınırına tabidir. Stream'i veya kaydı tune/stop/analog route komutları öncesi kontrollü kapatın. Ayrıntılı adlandırma kuralları [FM README](../android/fm/README.md#kayıt).

## GPS zaman ve konum katmanı

GPS (Global Positioning System) bir GNSS (Global Navigation Satellite System) sistemidir. NMEA (National Marine Electronics Association) cümleleri GPS alıcısının metinsel verileridir. Fix bir konum/zaman çözümü, UTC (Coordinated Universal Time) ortak zaman referansı, anchor ise UTC ile monotonik gözlem anının eşleşmesidir. Holdover, yeni gözlem olmadan bu eşleşme ile süre ilerletmektir. Rollover, GPS hafta sayacının çevrim sonunda sıfırlanması sonucu oluşabilen tarih sapmasıdır. [Sözlük: konum ve zaman](glossary.md#konum-ve-zaman).

| Sınıf | Sorumluluk |
| --- | --- |
| `GpsTimeService` | LocationManager, NMEA/status listener, ADB komutları, runtime interval, foreground service, snapshot. |
| `GpsEpoch` | Sabit tarih penceresi ve tek 1024 hafta düzeltmesi. |
| `NmeaTimeParser` | RMC/ZDA, checksum ve takvim kontrolü. |
| `GpsFixValidator`, `GpsIntervalValidator` | Fix zamanının ve istek aralığının doğrulanması. |
| `ClockPolicy` | Kabul, anchor önceliği, yaş ve holdover. |
| `TimeKeeper` | Monotonik zaman tahmini, boot kimliği, sınırlı anchor kalıcılığı, JSON alanları. |
| `PositionState` | Konum geçerliliği ve yaşam döngüsü. |
| `BootReceiver` | Boot sonrası servis başlatma isteği; fiziksel reboot kabulü bekliyor. |
| `DebugActivity` | Zaman, konum ve GPS tanılama ekranı. |

Kaynak: [`gpstime/v10/`](../android/gps/app/src/main/java/com/fmweather/grandneo/gpstime/v10/).

### Zaman algoritması

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/gps-time-policy-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/gps-time-policy.svg">
  <img alt="GPS ve NMEA zaman anchor seçim önceliği" src="assets/gps-time-policy.svg">
</picture>

Zaman anchor'ı düzeltilmemiş UTC, düzeltilmiş UTC, monotonik gözlem zamanı ve origin taşır. `estimated_utc = anchor.utc + (now_elapsed - anchor.mono)`. Duvar saati/RTC kullanılmaz. Monotonik zaman ölçümü tek başına mutlak UTC doğruluğunu sağlamaz.

- RMC A veya V ve ZDA: checksum, takvim ve iki ilerleyen gözlem; UTC ve monotonic aralıkları en çok 10 s, aralarındaki fark en çok 2 s. Tekrarlar anchor yaşını yenilemez; leap second kabul edilmez.
- Tarih `2026-01-01 <= UTC < 2045-01-01` olmalıdır. Yalnız bu pencerenin 1024 hafta öncesine düşen gözlem bir kez düzeltilir (`619315200000` ms). Bu proje dönemi varsayımıdır; gelecekte güncellenmesi gerekir.
- Önce taze GPS fix anchor'ı (60 s), sonra taze NMEA (10 s), sonra en yeni geçerli holdover (1 saat) seçilir. Restore edilen anchor yeni canlı gözlem sayılmaz. Tahmin pencere dışına çıkarsa kullanılamaz.
- Anchor'lar private SharedPreferences'a en sık dakikada bir yazılır. Kernel boot UUID eşleşirse restore edilir; farklı veya okunamayan boot kimliğinde eski anchor kullanılmaz. v09 uygulama paketinden özel veriler otomatik taşınmaz.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/gps-week-rollover-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/gps-week-rollover.svg">
  <img alt="GpsEpoch tarih penceresi ve 1024 haftalık tek rollover düzeltmesi" src="assets/gps-week-rollover.svg">
</picture>

| Alan | Tüketici yorumu |
| --- | --- |
| `time_estimate_usable`, `time_estimated_utc` | İkisini birlikte doğrula; null ise zamanı bilinmiyor göster. |
| `time_quality` | GNSS_FIX_TIME / NMEA_TIME_UNVERIFIED / HOLDOVER / UNAVAILABLE |
| `time_source` | GPS_MONOTONIC / NMEA_MONOTONIC / UNAVAILABLE |
| `time_anchor_origin` | GPS_FIX / RMC_A / RMC_V / ZDA |
| `time_anchor_age_ms`, `time_rollover_weeks` | Yaş ve düzeltme bilgisi; doğruluk sınırı değil. |
| `time_is_authoritative_utc`, `time_accuracy_bound_ms` | false / null; sistem saatini otomatik senkronize etme yetkisi vermez. |

### Konum algoritması

`GPS_PROVIDER` callback'inden gelen konum zaman doğrulamasından ayrı işlenir. Enlem/boylam sonlu ve aralık içinde, accuracy pozitif, monotonik fix ilerliyor olmalıdır. 120 s üstünde stale. Servis durunca/provider kapanınca konum kullanılmaz; geçersiz yeni gözlem önceki geçerli koordinatı otomatik silmez. NMEA'dan koordinat fallback'i ve kalıcı konum saklama yoktur. `VALID`, mock-location tespiti veya bağımsız doğruluk denetimi değildir. Pi gerekirse daha sıkı yaş/doğruluk koşulları uygular.

## Pi tarafında entegrasyon sınırları

| Android'in sağladığı | Pi'nin üstlenmesi gereken |
| --- | --- |
| FM komutları ve readback | Tuner sahipliği, frekans politikasının uygulanması, hata sınıflandırması |
| RDS journal | Kalıcı kayıt, dedup ve ACK, istasyon kimliği denetimi |
| GPS ve UTC tahmini | Yaş/kalite kontrolü, LUT sorgusu, belirsizlik yönetimi |
| FMP1 PCM | Segmentleme, gap/session takibi, depolama ve ön işleme |
| Debug ekranı / snapshot | Dashboard için güvenli, token içermeyen veri sözleşmesi |

Android'de STT, LLM, otomatik meteoroloji bülteni tanıma ve verici LUT yoktur. [Pi servisi](../../Nurettin/) ayrı bileşendir. Entegrasyon sırasında iki farklı capture implementasyonunu eşzamanlı kullanmayın. ADB bağlantısı kaybında segmenti kapatıp durumu DEGRADED olarak bildir, stabil bağlantı ve yeni snapshot elde etmeden start/stop komutlarını tekrarlama. Gerçek güç, USB, RF geçişi, GPS fix ve uzun kayıt senaryoları fiziksel kabul kapsamındadır.

## Görsel teknik referans

Şemalar GitHub Markdown içinde yerel SVG olarak görüntülenir. Dosyalar [assets/](assets/) dizinindedir; harici font, betik veya görsel hizmeti kullanmaz. Her şema ilgili bölümdeki metinsel sözleşmenin görsel özetidir; uyuşmazlıkta uygulama kaynak kodu esas alınır.

| Şema | İlgili açıklama |
| --- | --- |
| [Sistem mimarisi](assets/system-architecture.svg) | [Teknik açıklama](../README.md#sistem-mimarisi) |
| [Samsung Binder](assets/samsung-binder.svg) | [Teknik açıklama](#cihaz-bağımlılığı-ve-binder) |
| [RDS canlı durum modeli](assets/fm-state-machine.svg) | [Teknik açıklama](#rds-ve-af-durum-modeli) |
| [RDS olay yaşam döngüsü](assets/rds-event-lifecycle.svg) | [Teknik açıklama](#kalıcı-olay-günlüğü) |
| [FMP1 binary paket](assets/fmp1-packet.svg) | [Teknik açıklama](#fmp1-ses-protokolü) |
| [FMP1 handshake](assets/fmp1-handshake.svg) | [Teknik açıklama](#taşıma) |
| [PCM tamponu](assets/pcm-buffer.svg) | [Teknik açıklama](#ses-yakalama-tampon-ve-sağlık) |
| [GPS UTC tahmini](assets/gps-time-policy.svg) | [Teknik açıklama](#zaman-algoritması) |
| [GPS rollover](assets/gps-week-rollover.svg) | [Teknik açıklama](#zaman-algoritması) |
| [ADB komut/yanıt](assets/adb-command-lifecycle.svg) | [Teknik açıklama](adb-guide.md#3-komut-zarfı-ve-yanıt-doğrulama) |
| [CI ve release](assets/ci-release-pipeline.svg) | [Teknik açıklama](build-and-release.md#kalıcı-release) |
