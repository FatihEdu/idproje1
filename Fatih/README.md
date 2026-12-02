# FM Weather — Android donanım köprüleri

[![FM derleme](https://github.com/FatihEdu/idproje1/actions/workflows/fatih-fm.yml/badge.svg?branch=main)](https://github.com/FatihEdu/idproje1/actions/workflows/fatih-fm.yml)
[![GPS derleme](https://github.com/FatihEdu/idproje1/actions/workflows/fatih-gps.yml/badge.svg?branch=main)](https://github.com/FatihEdu/idproje1/actions/workflows/fatih-gps.yml)

İstanbul Atlas Üniversitesi disiplinlerarası tasarım projesinin Android donanım erişim katmanı. Amaç, internet üzerinden hava durumu verisi almak yerine FM radyo yayınını yerel olarak dinleyebilen, konum ve zaman bilgilerini değerlendirebilen, Raspberry Pi 400 (veya muadili) üzerinde çevrimdışı çalışması hedeflenen bir meteoroloji sistemi geliştirmektir.

Bu dizin, telefonun FM alıcısı ve GPS donanımını Pi'ye açan iki bağımsız, rootsuz Android uygulamasını, bilgisayar tarafındaki tanılama istemcilerini, otomatik testleri ve entegrasyon belgelerini içerir. Android uygulamaları birer donanım köprüsüdür; STT (sesten metne), bülten tespiti, LLM (Large Language Model; büyük dil modeli) ile veri çıkarımı ve dashboard (gösterge paneli) bu APK'ların içinde çalışmaz.

> [!WARNING]
> **Güç tüketimi ve açılış davranışı:** GPS Bridge v10, Android açılışında `BOOT_COMPLETED` üzerinden ADB bağlantısı beklemeden GPS servisini başlatır; bataryalı kişisel kullanımda özellikle dikkat edilmelidir. FM Bridge 7r8'de açılış receiver'ı yoktur, ancak başlatılmış servis `START_STICKY` ile yeniden oluşturulabilir ve kalıcı çalışma tercihini geri yükleyebilir. Her iki köprü de çalışırken partial wake lock yeniler. USB kablosunu çıkarmak veya yalnız dijital ses aktarımını durdurmak donanımı kapatma garantisi vermez. Sürekli harici güç hedeflenmiştir; kullanılmadığında ilgili köprüye `stop` gönderin. GPS için sonraki telefon açılışında otomatik başlama yeniden gerçekleşebilir. Ayrıntılar: [FM güç politikası](android/fm/README.md#güç-tüketimi-ve-servis-yaşam-döngüsü), [GPS uyarısı](android/gps/README.md#otomatik-başlatma-ve-güç-tüketimi).

## İlk kez okuyorsanız

Bu bölüm, Android veya radyo donanımı konusunda ön bilgi gerektirmeden sistemin ne yaptığını anlatır. Ayrıntılı teknik terimler ve kısaltmalar için [terimler sözlüğüne](docs/glossary.md) başvurabilirsiniz.

- **FM (Frequency Modulation; frekans modülasyonu)** radyo yayınını taşıyan yöntemdir. Telefonun dahili alıcısı anten üzerinden yayını alır. **RDS (Radio Data System)** aynı yayınla taşınan istasyon adı ve metin gibi dijital yan bilgidir. RDS, sesin kendisi değildir.
- **GPS (Global Positioning System)** uydu tabanlı konum ve zaman sistemidir; **GNSS (Global Navigation Satellite System)** GPS gibi uydu navigasyon sistemlerinin genel adıdır. GPS köprüsü konumu ve UTC (Coordinated Universal Time; eşgüdümlü evrensel zaman) tahminini ayrı ayrı sağlar.
- **ADB (Android Debug Bridge)** bilgisayarın Android cihazına komut göndermesine, dosya aktarmasına ve bağlantı noktalarını yönlendirmesine yarayan geliştirici aracıdır. Pi, telefonun ekranına dokunmadan USB üzerinden iki uygulamayı kontrol eder.
- **PCM (Pulse Code Modulation; darbe kod modülasyonu)** sesin sayısal örnekler halinde temsilidir. FM sesi Samsung'un ses altyapısından sıkıştırılmamış PCM olarak okunur. Telefon üzerinde WAV dosyasına kaydedilebilir veya Pi'ye canlı gönderilebilir.
- **FMP1 (FM Packet Protocol v1; FM paket protokolü sürüm 1)** bu proje için tasarladığımız ikili ses aktarım protokolüdür. ADB'nin TCP port yönlendirme özelliği üzerine kuruludur; ses bloklarına sıra bilgisi ve uzunluk ekleyerek alıcının eksik örnekleri fark etmesini sağlar. Hazır Samsung/Android protokolü veya ses codec'i değildir.

Bir örnek: Pi, ADB ile 103 MHz'e ayarlama komutu gönderir. FM köprüsü Samsung'un radyo donanımını kontrol eder, istasyon metnini RDS olarak ve sesi FMP1 ile Pi'ye aktarır. GPS köprüsü ayrıca konum ve zaman tahmini verir. Pi daha sonra sesin hangi bölümünün hava durumu bülteni olduğunu belirlemek ve metne dönüştürmek üzere ayrı işleme katmanlarına aktarabilir. Bu son aşamalar bu APK'ların görevi değildir.

## APK dosyalarını indir

APK (Android Package), telefona kurulabilen uygulama paketidir. API (Application Programming Interface; uygulama programlama arayüzü) seviyesi 17, Android 4.2 ailesinin arayüz seviyesidir; hedef cihazımız Android 4.2.2 çalıştırır.

| Uygulama | Sürüm / versionCode | Hedef cihaz | İndirme |
| --- | --- | --- | --- |
| FM Bridge | 0.7.8 (7r8) / 15 | Samsung Galaxy Grand Neo GT-I9060, Android 4.2.2 (API 17) | [FM-Bridge-GrandNeo-API17.apk](https://github.com/FatihEdu/idproje1/releases/download/android-latest/FM-Bridge-GrandNeo-API17.apk) |
| GPS Bridge | 0.10.0 (v10) / 11 | Android API 17; GT-I9060 üzerinde geliştirilmiştir | [GPS-Bridge-API17.apk](https://github.com/FatihEdu/idproje1/releases/download/android-latest/GPS-Bridge-API17.apk) |

Güncel başarılı derlemeler tek bir [Android release'inde](https://github.com/FatihEdu/idproje1/releases/tag/android-latest) tutulur. Bağlantılar sabittir, dosyalar güncellenebilir. Bunlar geliştirme derlemeleridir; bağımsız cihaz sertifikasyonu veya kararlı üretim sürümü anlamına gelmez.

> [!IMPORTANT]
> FM uygulaması yalnızca API 17 ve `Build.MODEL == GT-I9060` koşulunu sağlayan cihazda donanım işlemlerini destekler. GPS uygulaması standart Android konum API'lerini kullanır; başka markalarda teorik olarak çalışabilir, ancak diğer cihazlar ve yeni Android sürümleri doğrulanmamıştır. İki APK'nın da minSdk ve targetSdk değeri 17'dir; bu bilgi tek başına cihaz uyumluluğu garantisi değildir.

## İçindekiler

- [İlk kez okuyorsanız](#ilk-kez-okuyorsanız)
- [Terimler sözlüğü](docs/glossary.md)
- [Sistem mimarisi](#sistem-mimarisi)
- [FM köprü uygulaması](#fm-köprü-uygulaması)
- [GPS köprü uygulaması](#gps-köprü-uygulaması)
- [Kurulum ve ilk kullanım](#kurulum-ve-ilk-kullanım)
- [ADB ve veri sözleşmesi](#adb-ve-veri-sözleşmesi)
- [USB üzerinden ses aktarımı](#usb-üzerinden-ses-aktarımı)
- [Pi entegrasyonu](#pi-entegrasyonu)
- [FM sürekli kayıt, saat sinyali ve recovery yardımcısı (V6)](tools/auxiliary/README.md)
- [Kaynak kod organizasyonu](#kaynak-kod-organizasyonu)
- [Derleme test ve yayınlama](#derleme-test-ve-yayınlama)
- [Doğrulama durumu](#doğrulama-durumu)
- [Teknik belgeler](#teknik-belgeler)

## Sistem mimarisi

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/system-architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/system-architecture.svg">
  <img alt="FM ve GPS köprülerinden Raspberry Pi ve hedeflenen işleme katmanlarına veri akışı" src="docs/assets/system-architecture.svg">
</picture>

Android katmanı donanımı kontrol eder ve gözlemleri aktarır. Pi tarafı frekans politikasını, kayıt zamanlamasını, verilerin kalıcı kaydını, olay ACK'lerini ve sonraki işleme aşamalarını yönetir. Şemadaki ön işleme/STT/LLM/dashboard, hedeflenen sistem akışıdır; bu klasörde tamamlanmış bileşenler olarak sunulmaz.

| Tasarım kararı | Gerekçe |
| --- | --- |
| İki ayrı APK | FM üreticiye özgüdür; GPS farklı yaşam döngüsü ve standart Android API'lerine sahiptir. |
| USB üzerinden ADB | Root veya telefonda ayrı web sunucusu gerektirmeden kontrol ve tanılama. |
| FMP1 üzerinden ham PCM | Sıkıştırma kaybı olmadan ses; Pi'de işleme motoru seçimi serbest. |
| Foreground service (bildirimli arka plan servisi) ve sınırlı wake lock (işlemciyi uyanık tutma kilidi) | Ekran kapalı kullanım hedefi; kesintisiz çalışma garantisi değildir. |
| Olay günlüğü ve ACK (alındı/onay bildirimi) | RDS gözlemleri alındıktan sonra host tarafında kalıcı kayda alınabilir. |
| Monotonik zaman | Android duvar saati hatalı olsa bile gözlemlerin yaşını hesaplayabilmek. |
| Yerel işlem | Android köprülerinin çalışması için internet bağlantısı gerekmez; CI araçlarının indirilmesi ayrıdır. |

## FM köprü uygulaması

Paket: `com.fmweather.grandneo.bridge07` · Servis: `.FmService` · ADB çıktı işareti: `FMWEATHER_JSON:`.

FM Bridge, Grand Neo'nun dahili FM donanımına üreticinin gizli Binder arayüzleri üzerinden ulaşır. Binder, Android'de süreçler arası iletişimi (IPC, Inter-Process Communication) sağlayan mekanizmadır. Uygulamamız doğrudan radyo sürücüsüne erişmek yerine Samsung sistem servisinden işlem ister. HAL (Hardware Abstraction Layer; donanım soyutlama katmanı), Android ses altyapısının üretici donanımıyla konuşmasını sağlar. [Donanım erişimi ayrıntıları](docs/architecture.md#cihaz-bağımlılığı-ve-binder). Modern Samsung `SemFmPlayer` API'sine doğrudan bağımlı değildir; eski `FMPlayer` sistem servisi, `IFMPlayer` ve `IFMEventListener` arayüzleri, sabit transaction numaraları ve üreticiye özgü ses yönlendirmesi kullanılır. OEM framework dosyaları dağıtılmaz.

| İşlev | Uygulama |
| --- | --- |
| FM açma/kapatma ve frekans | 87.500–108.000 kHz, 50 kHz adım; frekans `long` olarak gönderilir. |
| Analog ses | Telefon hoparlörü veya kablolu kulaklık; Bluetooth modu kaldırılmıştır. |
| USB dijital ses | FM_RX (9), 44.100 Hz, stereo, signed PCM16 LE. |
| Yerel WAV | Telefon ortak depolamasında `Music/FMWeather/`; kayıt adı onayı ve eksik kayıt ayrımı. |
| RDS | PS, RT, PI/ECC, ham RT+ etiketleri, AF olayları; canlı durum ve SQLite olay günlüğü. |
| AF | Aç/kapa, durum okuma, geçiş iptal isteği; gerçek RF geçişi henüz doğrulanmamıştır. |
| Tanılama | RSSI/SNR ham değerleri, durum yaşı, cevaplar, kuyruk ve ses sayaçları. |

RDS alanları: PS (Programme Service; istasyon adı), RT (RadioText; yayın metni), PI (Programme Identification; program kimliği), ECC (Extended Country Code; genişletilmiş ülke kodu), RT+ (RadioText Plus; metin içeriğini etiketleme), AF (Alternative Frequencies; alternatif frekanslar). RSSI (Received Signal Strength Indicator; alınan sinyal gücü göstergesi) ve SNR (Signal-to-Noise Ratio; sinyal/gürültü oranı) radyo tanılamasında kullanılır.

RDS'nin etkin olması, içerik alındığı anlamına gelmez. PS/RT alanları null olabilir; son gözlem yaşı ve frekans kontrol edilmelidir. Tam AF listesi, ham RDS blokları ve CT (Clock Time) bu Binder arayüzünde desteklenmez. RT+ altı ham tamsayı olarak aktarılır; PI/ECC ve RT+ için frekans aidiyeti kesin değildir.

Ayrıntılar: [FM kaynak belgesi](android/fm/README.md), [teknik mimari](docs/architecture.md#fm-donanım-katmanı), [ADB rehberi](docs/adb-guide.md).

## GPS köprü uygulaması

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/gps-time-policy-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/gps-time-policy.svg">
  <img alt="GPS ve NMEA anchor seçimi ve UTC tahmini" src="docs/assets/gps-time-policy.svg">
</picture>

Paket: `com.fmweather.grandneo.gpstime.v10` · Servis: `.GpsTimeService` · ADB çıktı işareti: `FMGPS_JSON:`.

GPS fix, alıcının kabul edilebilir bir konum/zaman çözümü üretmesi; NMEA (National Marine Electronics Association) ise bu tür cihazların metinsel ölçüm cümlelerinde kullanılan standart ailesidir. Anchor, bir UTC gözlemini alındığı monotonik zamanla eşleştiren referanstır. Holdover, yeni gözlem yokken bu referans üzerinden süre ilerleterek tahmin yapmaktır. Monotonik saat, duvar saati ayarlarından bağımsız olarak geçen süreyi ölçer.

GPS Bridge, standart `LocationManager`, `LocationListener`, `GpsStatus` ve `GpsStatus.NmeaListener` arayüzlerini kullanır. İki farklı çıktı üretir: GPS sağlayıcısından konum ve GNSS/NMEA gözlemlerinden monotonik saate dayalı UTC tahmini. Konum fix'i olmadan NMEA zamanı gözlenebilir; bu, koordinat veya doğrulanmış saat elde edildiği anlamına gelmez.

| Durum / kural | Açıklama |
| --- | --- |
| `GNSS_FIX_TIME` | En fazla 60 s yaşında kabul edilmiş canlı GPS zaman gözlemi. |
| `NMEA_TIME_UNVERIFIED` | En fazla 10 s yaşında kabul edilmiş canlı RMC (Recommended Minimum Specific GNSS Data) / ZDA (Time & Date) cümlelerinden alınan zaman. |
| `HOLDOVER` | Aynı boot içinde en fazla 1 saatlik geçerli anchor üzerinden tahmin. |
| `UNAVAILABLE` | Kullanılabilir zaman yok. |
| GPS konumu | Sonlu koordinat, pozitif accuracy, ilerleyen fix zamanı; maksimum yaş 120 s. |
| Rollover | 1024 haftalık tek düzeltme; 2026-01-01 dahil, 2045-01-01 hariç takvim penceresi. |
| Güncelleme aralığı | 1.000–3.600.000 ms; GPS Location istek aralığı, NMEA hız garantisi değil. |

Uygulama sistem saatini ayarlamaz, RTC/Android duvar saatini zaman tahmini girdisi olarak kullanmaz. `time_is_authoritative_utc=false`, `time_accuracy_bound_ms=null`. Pi sistem saati bu tahmine göre körlemesine değiştirilmemelidir. Konum yokken null değerleri sıfıra çevirmeyin. Koordinatlar kalıcı olarak saklanmaz; aynı boot içindeki zaman anchor'ları sınırlı sıklıkta saklanabilir.

Ayrıntılar: [GPS kaynak belgesi](android/gps/README.md), [zaman ve konum mimarisi](docs/architecture.md#gps-zaman-ve-konum-katmanı).

## Kurulum ve ilk kullanım

Gerekenler: GT-I9060 / Android 4.2.2 (FM için), GPS donanımı, veri aktarabilen USB kablosu, FM anteni olarak uygun kablolu kulaklık/AUX bağlantısı, Pi veya bilgisayarda ADB. Python 3, host tanılama betikleri için gereklidir. Telefonda USB debugging ve GPS sağlayıcısı elle etkinleştirilmelidir.

APK'ları yukarıdaki bağlantılardan indirip bulunduğunuz dizinde çalıştırın. Aşağıdaki örnekler Bash içindir; seri numarasını kendi cihazınızdan alın.

```bash
adb devices -l
export SERIAL=YOUR_ADB_SERIAL
adb -s "$SERIAL" shell getprop ro.product.model
adb -s "$SERIAL" shell getprop ro.build.version.sdk
adb -s "$SERIAL" install FM-Bridge-GrandNeo-API17.apk
adb -s "$SERIAL" install GPS-Bridge-API17.apk
```

Kurulu uygulamalar için önce sürüm ve imza uyumluluğunu kontrol edin. `adb install -r` yalnız uyumlu imza ve sürümle kullanılabilir. İmza uyuşmazlığında otomatik uninstall veya `pm clear` yapmayın; ayarlar ve özel veriler kaybolabilir. CI anahtarları şu anda kalıcı değildir.

Kurulumdan sonra [Pi hızlı başlangıç](docs/pi-quickstart.md) belgesindeki adımlarla FM/GPS servislerini başlatın. Aynı FM donanımını kullanan stok uygulamaları veya başka capture istemcilerini eşzamanlı çalıştırmayın.

## ADB ve veri sözleşmesi

ADB ile bir komut gönderir, sonucu ayrı bir sorguyla okuruz. JSON (JavaScript Object Notation), bu sonucu makine tarafından okunabilir anahtar/değer yapısıyla taşır; snapshot son gözlem anındaki durum görüntüsüdür. ACK, isteğin uygulama tarafından işlenmesine ilişkin onaydır; fiziksel donanım durumunu ayrıca kontrol ederiz.

Komutlar `am startservice` üzerinden, durum ve olaylar `dumpsys activity service` üzerinden alınır. Her yeni istek benzersiz `request_id`, negatif olmayan `sequence` ve `action` içermelidir. Örnek:

```bash
adb -s "$SERIAL" shell am startservice --user 0 \
  -n com.fmweather.grandneo.bridge07/.FmService \
  --es action start --es request_id fm_start_example_1 --ei sequence 1
adb -s "$SERIAL" shell dumpsys activity service com.fmweather.grandneo.bridge07/.FmService
```

Örnek ID'yi her yeni işlemde değiştirin. `Starting service` yalnızca Android'in isteği teslim ettiğini gösterir. Snapshot içindeki `responses` listesinden ID, sequence, action ve `ok=true` eşleşmesini kontrol edin; ardından gerçek donanım durumunu doğrulayın. Komutları sıraya koyun. FM ve GPS servis girişleri manifestte `android.permission.DUMP` ile korunur. Telefonun ADB yetkisi güven sınırının parçasıdır.

| Alan | Tüketici davranışı |
| --- | --- |
| `session_id` | Oturum değişiminde eski gözlem ve stream varsayımlarını sıfırla. |
| `monotonic_ms`, yaş alanları | Cihaz içi süreleri ölç; doğrulanmış UTC olarak yorumlama. |
| `fm`, `status_error`, `status_age_ms` | Son gözlemi değerlendir; null/eski değeri geçerli kabul etme. |
| `rds`, `events`, `journal_overflow` | Canlı durum ile kalıcı olay kuyruğunu ayrı işle. |
| `digital_audio` | Mod, durum, oturum, port, sayaçlar ve temizliği doğrula; token'ı gizli tut. |
| `position`, `time_quality` | Konum ve zaman geçerliliğini ayrı değerlendir. |

Tam komut listesi, alan anlamları, gerçek JSON örnekleri ve hata kurtarma adımları [ADB rehberinde](docs/adb-guide.md) bulunur.

## USB üzerinden ses aktarımı

ADB, yalnızca shell komutları çalıştırmaz; `adb forward` ile bilgisayardaki bir TCP (Transmission Control Protocol) bağlantı noktasını telefondaki bir bağlantı noktasına bağlayabilir. TCP, sıralı bir byte akışı sunar; kendi başına ses bloklarının nerede başladığını söylemez. USB ile bağlı olduğumuzda bu tünel için Wi-Fi veya internet gerekmez.

Bu özelliği kullanmak için **FMP1 (FM Packet Protocol v1)** protokolünü geliştirdik. Telefon, Samsung'a özgü FM_RX (9) ses kaynağını Android `AudioRecord` ile okur. Yerel kayıt modunda PCM'yi WAV (Waveform Audio File Format) dosyasına yazar; canlı aktarım modunda aynı PCM'yi sınırlı bir kuyruğa ve ardından Java TCP soketine gönderir. Linux'ta soket ve dosya birer file descriptor (FD; açık kaynak tanıtıcısı) ile temsil edilebilir; ancak burada `AudioRecord`'a bir soket FD'si verilmez, uygulama byte'ları okuyup ayrı bir sokete yazar. FD'nin kendisi USB üzerinden taşınmaz.

FMP1 her PCM bloğunun önüne 12 byte başlık koyar: ilk ses frame'inin sıra numarası ve ses verisinin byte uzunluğu. Bir PCM frame'i o örnekleme anındaki iki kanalın örneklerinden oluşur. Alıcı bir sonraki beklenen frame'i hesaplayabilir; sıra numarası ileri atladıysa uygulama seviyesinde eksik ses olduğunu raporlar. Sıkıştırma, zaman damgası veya sesin içeriğini doğrulama bu protokolün işlevi değildir.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/fmp1-packet-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/fmp1-packet.svg">
  <img alt="FMP1 blok başlığı: first_frame, payload_bytes ve PCM payload" src="docs/assets/fmp1-packet.svg">
</picture>

Telefonun TCP sunucusu yalnız loopback (kendi cihazına ait `127.0.0.1` adresi) üzerinde dinler. Pi, ADB port yönlendirmesi ile kendi loopback adresindeki porta bağlanır. Rastgele oturum token'ı ve session ID (oturum kimliği) eşleşmesi kontrol edilir. Kontrol mesajları PCM kanalından ayrı olarak ADB üzerinden geçer. Tek stream istemcisi vardır; yerel WAV kaydı ve stream eşzamanlı kullanılamaz.

| Parametre | Değer |
| --- | --- |
| Örnekleme | 44.100 Hz |
| Kanallar / bit derinliği | 2 / 16 bit |
| Kodlama | PCM_S16LE (işaretli 16 bit, little-endian; sol/sağ örnekler dönüşümlü) |
| Frame boyutu | 4 byte |
| PCM veri hızı | 176.400 byte/s (1,4112 Mbit/s) |
| Blok başlığı | 12 byte, big-endian `!qI` |
| Payload | 4–8192 byte, 4'ün katı |
| Tampon | 32 blok, dolduğunda eski blok düşürülür |

Referans istemciyi kullanmak için FM önceden açık olmalı ve eski dijital oturum temiz kapanmış olmalıdır. Aşağıdaki komut repo kökünden çalıştırılır:

```bash
python3 Fatih/android/fm/fm_stream.py --serial "$SERIAL" \
  --seconds 1200 --out capture.wav
```

İstemci 5–3600 saniye kabul eder ve WAV ile aynı isimli JSON raporu oluşturur. 20 dakika için nominal PCM boyutu 211,68 MB, bir saat için 635,04 MB'dır (ondalık MB, WAV başlığı hariç). Betik üretim scheduler'ı değildir. `STREAM_CAPTURED_UNVERIFIED` sesin otomatik dinlenip doğrulandığı anlamına gelmez; gap, durum ve stop kontrolü yapılır. Hata halinde kör tekrar başlatma yapılmamalıdır. Tam wire format, boşluk hesabı ve sayaçlar [teknik mimaride](docs/architecture.md#fmp1-ses-protokolü) açıklanmıştır.

## Pi entegrasyonu

[Nurettin'in Pi kontrol servisi](../Nurettin/) donanım kontrolü, FMP1 alımı, WAV ve JSON iş emri oluşturma gibi işlevleri içerir. `fm_stream.py` Android donanım protokolünün bağımsız tanılama istemcisidir; üretim servisiyle aynı anda tuner veya stream kontrolü yapmamalıdır.

İlk açılışta GPS fix yoksa proje varsayılanı 103.000 kHz'dir. Geçerli konumla çevrimdışı verici LUT'u (Look-Up Table; arama tablosu) üzerinden seçim ve RDS istasyon kimliği denetimi Pi'nin sorumluluğudur; LUT bu Android kaynak paketine dahil değildir. GPS kaybı tek başına çalışan istasyonu değiştirmek için gerekçe değildir. AF'ye güvenmeden önce fiziksel geçiş testi gerekir. Ses ön işleme ve bülten segmentasyonu ayrı bir katman olarak tasarlanmalıdır; mevcut Android klasörü bunları içermez.

## Kaynak kod organizasyonu

```text
Fatih/
├── README.md
├── android/
│   ├── fm/
│   │   ├── README.md
│   │   ├── fm_stream.py
│   │   ├── android/fm-bridge/       # Java, manifest, resources, Gradle metadatası
│   │   ├── scripts/                # API17 derleme, test, toolchain indirme
│   │   ├── tests/                  # Java ve Python regresyonları
│   │   └── third_party/            # Araç zinciri kilit dosyası
│   └── gps/
│       ├── README.md
│       ├── app/                    # Java, manifest, resources
│       ├── gps_time_client.py
│       ├── gps_acceptance.py
│       ├── gps_test.cmd
│       ├── list_project_apps.cmd
│       ├── tests/                  # Java/Python ve NMEA replay verisi
│       └── build.gradle, settings.gradle, gradle.properties
└── docs/
    ├── glossary.md               # Teknik terimler ve kısaltmalar
    ├── architecture.md
    ├── build-and-release.md
    ├── adb-guide.md
    └── pi-quickstart.md
```

Workflow giriş noktaları repo kökündeki [`.github/workflows/`](../.github/workflows/) dizinindedir; kaynaklar kendi bileşen klasörlerinde kalır.

## Derleme test ve yayınlama

CI (Continuous Integration; sürekli entegrasyon), kaynak değişikliklerini otomatik test edip derleyen süreçtir. CD (Continuous Delivery; sürekli teslim) burada başarılı APK çıktısının GitHub Releases üzerinden yayımlanmasıdır. SHA-256, dosya içeriğini 256 bitlik bir özetle temsil eden hash algoritmasıdır; byte olarak aynı APK'yı yeniden yüklemeyi önlemek için kullanılır.

| | FM | GPS |
| --- | --- | --- |
| Java | ECJ 3.33.0, Java 7 kaynak hedefi, JDK 17 runtime | Java 7 kaynak/hedef, JDK 17 |
| Android | Gerçek Platform 17 stubları, DEX035, v1 imza | compileSdk 35, min/targetSdk 17, Gradle debug APK |
| Araç zinciri | SHA-256 kilitli Platform 17, Build-Tools 35, ECJ | Gradle 8.9, AGP 8.7.3 |
| CI | [fatih-fm.yml](../.github/workflows/fatih-fm.yml) | [fatih-gps.yml](../.github/workflows/fatih-gps.yml) |

Her workflow yalnız ilgili bileşenin Markdown dışı dosyası veya kendi YAML dosyası değiştiğinde `main` push / `main` hedefli PR için çalışır; manuel çalıştırma da desteklenir. Testlerden sonra APK ve o commit'e ait kaynak ZIP Actions artifact olarak saklanır. Başarılı `main` push veya manuel build'de ayrı `publish` job'u APK'nın SHA-256 değerini ortak release'deki dosya ile karşılaştırır. Aynıysa yükleme yapmaz. PR'larda release yayını yoktur. `Fatih/README.md`, `Fatih/docs/` (SVG şemaları dahil) ve iki Android dizinindeki `.md` güncellemeleri mevcut path filtreleriyle tek başına Android build'i başlatmaz.

> [!NOTE]
> SHA-256 denetimi dosya tekrar yüklemesini engeller, derlemeyi engellemez. Kalıcı imzalama anahtarı ve birebir tekrarlanabilir build henüz yapılandırılmadığından aynı kaynak yeni APK hash'i üretebilir. Release değiştirilebilir niteliktedir; tag güncel APK'ların tam kaynak commit'ini tek başına temsil etmeyebilir. Ayrıntılar [derleme ve yayınlama rehberinde](docs/build-and-release.md).

## Doğrulama durumu

1 Aralık 2026 itibarıyla [FM CI](https://github.com/FatihEdu/idproje1/actions/runs/46659373200) ve [GPS CI](https://github.com/FatihEdu/idproje1/actions/runs/46659373242) `8e299c60f812a0e3f27679f1cea91e8f8ad5294b` üzerinden başarılı tamamlandı ve iki APK ortak release'e yüklendi. Bu CI sonucu fiziksel telefon veya Pi testinin yerini tutmaz.

| Doğrulama | Durum |
| --- | --- |
| FM 7r8 ve GPS v10 Java/Python CI testleri, APK derleme, ilk release yayını | Başarılı |
| FM/RDS, AF açma-kapatma, USB PCM ve olay ACK (29 Kasım cihaz kayıtları) | Gözlendi |
| 60 saniye PCM alımı | 2.648.064 frame; alıcı gap=0; stop doğrulandı; native kayıp yokluğu kanıtlanmadı |
| Telefon tarafında yerel WAV | 7r7'de doğrulandı; 7r8 yeniden kayıt testi bekliyor |
| GPS NMEA no-fix zaman tahmini | Gözlendi; kesin UTC değil |
| Gerçek AF RF geçişi, GPS gerçek koordinat fix | Bekliyor |
| Uzun süreli güç/USB, reboot, Pi uçtan uca kabul | Bekliyor |
| Aynı hash ile gerçek CI no-op, kalıcı imza, deterministik APK | Henüz doğrulanmadı / yapılandırılmadı |

Fiziksel kanıt örnekleri [ADB rehberinde](docs/adb-guide.md#10-fiziksel-kabul-ve-gerçek-örnekler). Yeni fiziksel ölçüm yapılmadan sonuçlar genişletilmemelidir.

## Teknik belgeler

| Belge | İçerik |
| --- | --- |
| [Terimler sözlüğü](docs/glossary.md) | ADB, FMP1, PCM, Binder, RDS, GPS ve CI dahil kavramların açıklamaları |
| [Teknik mimari](docs/architecture.md) | Java bileşenleri, Binder, RDS, FMP1, GPS zaman politikası ve Pi sınırları |
| [Görsel teknik referans](docs/architecture.md#görsel-teknik-referans) | 11 SVG şemasının konu bazlı dizini |
| [ADB kullanım ve entegrasyon rehberi](docs/adb-guide.md) | Kurulum, komut sözleşmesi, ACK, veri alanları, kurtarma ve cihaz testleri |
| [Pi hızlı başlangıç](docs/pi-quickstart.md) | Bash komutları ve günlük tanılama |
| [Derleme ve yayınlama](docs/build-and-release.md) | Yerel CI karşılığı, test matrisi, APK doğrulama ve release sınırlamaları |
| [FM ayrıntıları](android/fm/README.md) | RDS, AF, WAV ve FMP1 sözleşmesi |
| [GPS ayrıntıları](android/gps/README.md) | Konum, NMEA, saat politikası ve kabul testi |

Kaynak temeli: FM `63c33c16ba02bb9aef4f389a12679added242be7`, GPS `e688ac5b8b578489acdef048302247369818e0d2` (önceki geliştirme paketlerinin referansları). Güncel monorepo kaynağı ve CI çalıştırma kayıtları esas alınmalıdır. Teknik şemalar yerel SVG kaynak dosyalarıdır; güncellemelerde ilgili kaynak kodu ve şemalar birlikte kontrol edilmelidir.
