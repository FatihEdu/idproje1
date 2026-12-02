# GPS Time Bridge

**0.10.0 (v10) · Android 4.2.2 / API 17**

Rootsuz GPS (Global Positioning System; küresel konumlama sistemi) zaman tahmini ve konum köprüsü. GNSS (Global Navigation Satellite System), GPS gibi uydu navigasyon sistemlerinin genel adıdır. Uygulama Android'in konum gözlemlerini ve NMEA (National Marine Electronics Association) biçimindeki metinsel zaman cümlelerini okur; bunları ADB (Android Debug Bridge) üzerinden JSON olarak Pi'ye sunar. UTC (Coordinated Universal Time) tahmini sistem saatini doğrudan değiştirmez. [ADB rehberi](../../docs/adb-guide.md).

**[Güncel GPS APK dosyasını indir](https://github.com/FatihEdu/idproje1/releases/download/android-latest/GPS-Bridge-API17.apk)** · [Ana README](../../README.md) · [Teknik mimari](../../docs/architecture.md#gps-zaman-ve-konum-katmanı) · [Derleme ve yayınlama](../../docs/build-and-release.md) · [Terimler sözlüğü](../../docs/glossary.md)

GPS köprüsü standart Android `LocationManager`, `LocationListener`, `GpsStatus` ve `GpsStatus.NmeaListener` arayüzlerini kullanır; Samsung FM Binder bağımlılığı yoktur. Min/targetSdk 17, geliştirme cihazı GT-I9060. Diğer telefon ve modern Android sürümlerinde fiziksel uyumluluk doğrulanmamıştır.

## Otomatik başlatma ve güç tüketimi

> [!WARNING]
> **Yüksek pil tüketimi — sürekli harici güç önerilir.** GPS Time Bridge v10, konum ve zaman gözlemlerini kesintisiz sağlayabilmek için GPS konum güncellemelerini ve GNSS/NMEA dinleyicilerini aktif tutar; işlemcinin uyumasını önleyen partial wake lock periyodik olarak yenilenir. Geliştirme cihazında, normalde yaklaşık 10 gün dayanabilen pilin GPS servisi açıkken bir gece içinde tükendiği gözlemlenmiştir. Bu, kontrollü enerji ölçümü değildir; cihaz, pil sağlığı ve alım koşullarına bağlıdır. Mevcut tasarım, karavanda USB üzerinden sürekli beslenen telefon varsayımına göre yapılmıştır. Bataryayla kullanımda dikkat edin; GPS gerekmiyorsa ADB üzerinden `stop` komutuyla servisi durdurun. İleride ihtiyaç bazlı GPS etkinleştirme ve wake lock politikası iyileştirilebilir.

**FM köprüsünden önemli fark:** GPS v10 manifestinde `RECEIVE_BOOT_COMPLETED` izni ve `BootReceiver` bulunur. Android açılış bildirimi ulaştığında receiver, ADB bağlantısı veya kullanıcı arayüzü beklemeden `action=start` ile GPS servisini başlatır. GPS sağlayıcısının kullanılabilir olması yine gereklidir; açılışın gerçek cihazda uzun süreli doğrulaması henüz yapılmamıştır. Çalışan GPS servisi 90 saniyelik partial wake lock'u 30 saniyede bir yeniler. USB bağlantısının kesilmesi tek başına GPS'i durdurmaz.

Bataryalı kullanımda [ADB rehberine](../../docs/adb-guide.md) uygun `stop` komutu gönderin; eşleşen başarılı yanıt ve taze durum bilgisiyle `running=false` ve `wake_lock_held=false` olduğunu doğrulayın. `stop` mevcut çalışmayı durdurur, boot receiver'ı devre dışı bırakmaz: sonraki telefon açılışında servis yeniden başlayabilir. Bu nedenle GPS Bridge'i kişisel telefonda deneme amacıyla kuranların açılış davranışından haberdar olması gerekir.

## Konum

Fix, alıcının ürettiği konum çözümüdür. Callback, Android'in yeni gözlemi uygulamaya ilettiği çağrı; provider ise gözlemin geldiği konum sağlayıcısıdır. Accuracy, metre cinsinden tahmini konum doğruluğudur; bağımsız ölçüm garantisi değildir.

`FMGPS_JSON` içindeki `position` nesnesi mevcut GPS_PROVIDER callback'inden üretilir; ek konum isteği, NMEA koordinat fallback'i veya internet yoktur. Sonlu ve geçerli koordinatlar, pozitif accuracy ve ilerleyen monotonic fix zamanı gerekir. Konum zaman doğrulamasından önce değerlendirilir. Maksimum yaş 120000 ms; geçersiz yeni gözlem önceki geçerli konumu silmez. Servis durduğunda veya provider kapandığında konum kullanılmaz. Koordinatlar kalıcı olarak saklanmaz. API17 mock-location tespiti ve bağımsız konum doğrulaması sağlamaz. Accuracy bir tahmindir. 0,0 geçerli olabilir; fix yoksa null döner.

Pi, session, running, provider, position.valid, yaş ve accuracy alanlarını kontrol etmeli; geçersiz konumda mevcut frekansı korumalıdır. `VALID` bağımsız doğrulama anlamına gelmez.

## Saat politikası

RMC (Recommended Minimum Specific GNSS Data) ve ZDA (Time & Date), NMEA cümle türleridir. Checksum, cümledeki byte'ların aktarım bütünlüğünü kontrol eden özet değerdir. Anchor, UTC gözlemi ve o anda okunan monotonik saatin eşleşmesidir; holdover yeni gözlem yokken aradan geçen süreyi bu UTC'ye ekleyerek yapılan tahmindir. Rollover, GPS hafta sayacı çevrimi nedeniyle tarihin 1024 hafta kayabilmesidir. [Konum ve zaman sözlüğü](../../docs/glossary.md#konum-ve-zaman).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/gps-time-policy-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../../docs/assets/gps-time-policy.svg">
  <img alt="GPS ve NMEA anchor seçimi" src="../../docs/assets/gps-time-policy.svg">
</picture>

- RMC/ZDA için checksum ve takvim doğrulaması gerekir; leap second reddedilir. RMC A/V kabul edilir. İki ilerleyen gözlem (en fazla 10 s aralık, en fazla 2 s fark) gerekir; tekrarlar yaşı sıfırlamaz.
- 1024 haftalık rollover yalnız sabit 2026-01-01 dahil / 2045-01-01 hariç pencereye göre düzeltilir. Pencere dışında tarih reddedilir; ikinci rollover otomatik uygulanmaz.
- GPS fix en fazla 60 s, NMEA en fazla 10 s, aynı boot içindeki holdover en fazla 1 saat. Boot UUID değişirse anchor geri yüklenmez. Kalıcılık dakikada en fazla bir yazımdır; Android duvar saati tahminde kullanılmaz.
- `time_is_authoritative_utc=false`; `time_accuracy_bound_ms` ve `time_last_verified_sync_age_ms` null. Monotonic osilatör kayabilir, yeni anchor ile saat sıçrayabilir.
- `time_quality`: GNSS_FIX_TIME, NMEA_TIME_UNVERIFIED, HOLDOVER, UNAVAILABLE. `time_source`: GPS_MONOTONIC, NMEA_MONOTONIC, UNAVAILABLE. `time_anchor_origin`: GPS_FIX, RMC_A, RMC_V, ZDA. `time_estimated_utc` ve `time_estimate_usable` birlikte değerlendirilir.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/gps-week-rollover-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../../docs/assets/gps-week-rollover.svg">
  <img alt="1024 haftalık GPS rollover ve tarih kabul penceresi" src="../../docs/assets/gps-week-rollover.svg">
</picture>

## ADB

Servis: `com.fmweather.grandneo.gpstime.v10/.GpsTimeService`. Komutlar: start, stop, status, configure; request_id, sequence ve interval_ms sözleşmesi için [ADB rehberi](../../docs/adb-guide.md). Python istemcisi `gps_time_client.py`.

## Kabul ve test

GPS ayarını elle açın. FM 7r8 ve GPS v10 dışında proje paketi olmamalı; servisler durmuş olmalı. `python gps_acceptance.py --seconds 120` yalnız GPS servisini başlatır/durdurur, ayar değiştirmez. Host ile saat uyumu bağımsız UTC doğrulaması değildir. Konum doğruluğu için gerçek açık hava fix testi gerekir. Boot autostart ve uzun süreli kararlılık henüz doğrulanmadı.

`python3 -m unittest discover -s tests -v` ile Python testleri; Java ve APK derlemesi Actions üzerinden.
