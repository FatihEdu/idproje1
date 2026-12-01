# FM Weather | Android kapanış ve ADB kullanım rehberi
29.11.2026 · GT-I9060 / Android 4.2.2 / API 17 · FM 0.7.8 + GPS 0.10.0

Bu rehber Android Debug Bridge (ADB) üzerinden FM ve GPS köprülerini kontrol etmeyi anlatır. ADB, USB debugging (USB hata ayıklama) yetkisi ile bilgisayardan Android shell komutlarını çalıştırabilir ve port yönlendirebilir. Kontrol sonucu JSON (JavaScript Object Notation) olarak okunur; ses ise FMP1 (FM Packet Protocol v1), bu proje için geliştirdiğimiz PCM blok aktarım protokolü ile taşınır. Teknik kavramlar için [terimler sözlüğü](glossary.md), temel akış için [ana README](../README.md).

## 1. Nihai teslim ve sınırlar

- FM: `com.fmweather.grandneo.bridge07`, versionName 0.7.8, versionCode 15. GPS: `com.fmweather.grandneo.gpstime.v10`, versionName 0.10.0, versionCode 11.
- Kaynaklar `Fatih/android/` altında; APK dosyaları [android-latest release](https://github.com/FatihEdu/idproje1/releases/tag/android-latest) üzerinden indirilir; derleme kaynak ZIP'leri Actions artifact olarak kalır.
- Pi 400 ile USB üzerinden ADB, PCM, RDS ve GPS; AUX/kulaklık anten olarak kullanılır. Root, internet, Bluetooth veya harici ses kartı gerekmez. Uzun süreli güç ve USB kararlılığı henüz doğrulanmadı.
- 7r8 cihazda FM, RDS, AF aç/kapat, PCM ve ACK testlerinden geçti. Yerel WAV kayıt 7r7'de doğrulandı; 7r8 yeniden kayıt testi yapılmadı. Analog ses dijital kayıt sırasında kesilebilir. AF gerçek geçişi ve GPS gerçek koordinat fix testi bekliyor.
- GPS v10 koordinat API'si mevcut; fix yokken null döner. UTC tahmini kesin saat değildir. Pi üretim servisi ve LUT bu paketin parçası değildir.

## 2. Kurulum ve bağlantı

Aşağıdaki örnekler Raspberry Pi/Linux Bash içindir. Tek telefonun seri numarasını `adb devices -l` ile bulun; Windows CMD için `$SERIAL` yerine gerçek seri numarası yazılır. Pi'de ADB'yi tek donanım yöneticisi kullansın. Telefondaki USB debugging yetkisi, GPS ayarı, anten ve USB güç bağlantısı kontrol edilir; stok Samsung FM/GPS test uygulamalarını eşzamanlı çalıştırmayın.

```bash
adb devices -l
export SERIAL=YOUR_ADB_SERIAL
adb -s "$SERIAL" shell getprop ro.product.model
adb -s "$SERIAL" shell getprop ro.build.version.sdk
adb -s "$SERIAL" shell pm list packages -3
adb -s "$SERIAL" shell dumpsys package com.fmweather.grandneo.bridge07
adb -s "$SERIAL" shell dumpsys package com.fmweather.grandneo.gpstime.v10
```

Beklenen cihaz GT-I9060 / SDK 17; kurulu proje paketleri yalnızca FM 7r8 ve GPS v10. Zaten kurulmuşsa tekrar kurmayın. Temiz cihaz için indirilen APK dosyalarının bulunduğu klasörde:

```bash
adb -s "$SERIAL" install FM-Bridge-GrandNeo-API17.apk
adb -s "$SERIAL" install GPS-Bridge-API17.apk
```

Güncellemede `install -r` kullanılabilir, ancak imza farklıysa işlem reddedilir. Otomatik uninstall/pm clear yapılmaz: ayarlar, özel kayıtlar ve RDS kuyruğu silinebilir. Mevcut APK'nın imza anahtarı arşive dahil değildir; sonraki sürümlerde kalıcı imza anahtarı yönetimi gerekir.

## 3. Komut zarfı ve yanıt doğrulama

Komut zarfı, işlem adı ve kimlik bilgilerini taşıyan alanlar bütünüdür. `request_id` her isteği tanır, `sequence` sıra bilgisidir. Snapshot son gözlem görüntüsüdür; ACK (Acknowledgment) ilgili isteğin onaylandığını gösterir. Polling, sonuç gelene kadar belirli aralıklarla yeniden sorgulamaktır.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/adb-command-lifecycle-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/adb-command-lifecycle.svg">
  <img alt="ADB komut gönderimi, donanım işlemi, dumpsys ve yanıt eşleştirme" src="assets/adb-command-lifecycle.svg">
</picture>

FM komutları `com.fmweather.grandneo.bridge07/.FmService`; GPS komutları `com.fmweather.grandneo.gpstime.v10/.GpsTimeService`. ADB `Starting service` yazısı, işin başarılı olduğu anlamına gelmez. Her yeni işlemde benzersiz request_id ve negatif olmayan int sequence kullanın. Aşağıdaki Bash yardımcıları komutu gönderir ve sonradan eşleştirmek için kimliği yazdırır; kendileri ACK beklemez. `timeout` Linux host komutudur. Üretimde aynı işi Python subprocess ve JSON parser ile yapın.

```bash
FM=com.fmweather.grandneo.bridge07/.FmService
GPS=com.fmweather.grandneo.gpstime.v10/.GpsTimeService
SEQ=0
send() {
  local component="$1" action="$2" rid
  shift 2
  SEQ=$((SEQ+1))
  rid=$(cat /proc/sys/kernel/random/uuid)
  printf 'request_id=%s sequence=%s action=%s\n' "$rid" "$SEQ" "$action"
  timeout 15s adb -s "$SERIAL" shell am startservice --user 0 \
    -n "$component" --es action "$action" --es request_id "$rid" \
    --ei sequence "$SEQ" "$@"
}
fm() { send "$FM" "$@"; }
gps() { send "$GPS" "$@"; }
fm_dump() { timeout 15s adb -s "$SERIAL" shell dumpsys activity service "$FM"; }
gps_dump() { timeout 15s adb -s "$SERIAL" shell dumpsys activity service "$GPS"; }
```

Her komuttan sonra ilgili dump'ı okuyup `FMWEATHER_JSON:` veya `FMGPS_JSON:` sonrasındaki JSON'u ayrıştırın. `responses` içinde request_id + sequence + action eşleşmeli ve ok=true olmalı; aksi halde hata veya belirsiz sonuç. Yanıt gelene kadar sınırlı polling (örnek 250 ms, toplam 12 s; host politikası) yapın, sonraki kontrol komutunu önceki sonuç belirlenmeden göndermeyin. Snapshot yok/JSON bozuk/timeout/error durumunu başarı saymayın. FM aynı request_id'yi bellekteki yanıt listesinde tekrar işleme almaz; restart sonrası kalıcı idempotency garantisi yok. GPS stop komutu servisi yok edebilir; ACK görülmeden servis kaybolabilir, stop durumu ayrıca doğrulanır. `status` FM donanım bilgisini tazeler; dump tek başına en son gözlemi gösterir.

## 4. FM açma, frekans, RDS

RDS (Radio Data System) FM yayınının sayısal yan verisidir; PS istasyon adı, RT yayın metni, PI program kimliği, ECC ülke kodu, RT+ metin etiketleri, AF alternatif frekanslar, CT saat bilgisidir. RSSI sinyal gücü göstergesi, SNR sinyal/gürültü oranıdır; tam terimler [radyo sözlüğünde](glossary.md#radyo-ve-rds).

İlk açılış (her satırdan sonra dump ve eşleşen yanıtı doğrulayın):

```bash
fm start
fm_dump
fm tune --el frequency_khz 103000
fm_dump
fm rds_on
fm_dump
fm status
fm_dump
```

Frekans kHz cinsinden long; 87.500–108.000 kHz, 50 kHz adımları. 103 MHz İstanbul MGM yayını ve GPS fix yoksa proje başlangıç varsayılanıdır. `fm.on=true`, `fm.frequency_khz` hedefle eşleşmeli; `fm.rds_enabled=true`, `fm.rds_listener_registered=true` beklenir. RSSI/SNR alanları ham değerler; kalibre edilmiş dBm/dB kabul etmeyin. `status_error`, `last_error`, `status_age_ms` kontrol edilir.

RDS için `rds.receiving`, `rds.frequency_khz`, `rds.ps`, `rds.rt`, `rds.content_age_ms`, ayrı PS/RT monotonic timestamp alanları okunur. RDS etkin olsa bile içerik null olabilir; eski frekansın metnini yeni frekansa bağlamayın. `events` içindeki `rds_ps_rt` (PS/RT/frekans), `rds_pi_ecc` (PI/ECC), `rds_rt_plus` (tags) ve AF olaylarını işleyin. `listen` callback kaydı için kullanılabilir; `rds_on` zaten listener kaydeder. RDS CT, tam AF listesi ve ham bloklar desteklenmiyor. `ct_supported`, `af_list_supported`, `raw_blocks_supported` false. `fm.rds_requested` istenen tercih, `fm.rds_enabled` donanım bayrağıdır. `fm.rds_reception_state`: FM_OFF, DISABLED, NOT_ARMED, WAITING, RECEIVING, STALE. FM kapalıyken rds_on yalnız tercih saklar; start/tune sırasında OFF→ON uygulanır. `rds_on` tekrar gönderilirse reset yapar. 15 saniyelik STALE eşiği heuristiktir; seyrek/sabit içerik tek başına arıza değildir. `rds.ps_age_ms`, `rt_age_ms`, `rt_plus_age_ms`, `pi_age_ms`, `ecc_age_ms`, `af_started_age_ms`, `af_received_age_ms`, `last_any_age_ms` monotonik ms; alınmamışsa null. last_any boş PS/RT callback ve AF dahil kabul edilen callback'leri kapsar, lifecycle olaylarını kapsamaz. RT+ altı ham int; PI/ECC ve RT+ frekans argümanı taşımadığından istasyon aidiyeti kesin değil. Tune/reset canlı alanları temizler; journal geçmişi kalır. Veri uzun süre gelmezse (örneğin 30–60 s) sınırlı rds_on recovery; PCM'i sırf RDS yok diye durdurmayın.

Olaylar en eski sıradan, en fazla 128'lik sayfalarda gelir. Önce Pi veritabanına transaction ile yazın; `event_id` ile dedup yapın. Yalnızca tamamı kalıcı kaydedilmiş sayfanın en yüksek seq değerini ACK edin; `ack` o seq dahil tüm eski olayları siler. Örnek: seq 1 ve 2 kaydedilmişse:

```bash
fm ack --el ack_seq 2
fm_dump
```

`journal_queued`, `journal_overflow` (10.000 kapasiteli kuyruk) ve `callback_queue_drops` izlenir. Taşmada yeni olaylar kaybedilebilir; geçmişteki eksikleri geri getirdiğini varsaymayın. Olayların telefon wall_time_ms alanı `UNVERIFIED`; UTC olarak kullanmayın. `session_id` değişimi, kernel boot ID ve süreklilik kontrolü önemlidir.

## 5. GPS: zaman ve konum sınırı

GPS (Global Positioning System) konum sağlayıcısı ve NMEA (National Marine Electronics Association) metin cümleleri ayrı gözlem yollarıdır. Fix konum çözümü, UTC ortak zaman referansı, anchor UTC ile monotonik gözlem zamanının eşleşmesidir. Holdover yeni gözlem olmadan bu referanstan tahmindir; ayrıntılar [konum ve zaman sözlüğünde](glossary.md#konum-ve-zaman).

Telefonda GPS açık olmalı. BootReceiver mevcut ama fiziksel reboot sonrası otomatik başlatma testi tamamlanmadı; Pi durum kontrolü ile gerektiğinde başlatsın.

```bash
gps start
gps_dump
gps status
gps_dump
```

İsteğe bağlı örnek: `gps configure --el interval_ms 1000` (1000–3600000 ms long; ayar GPS Location güncelleme isteğine ilişkindir, NMEA hızını garanti etmez). `gps stop` örneklemeyi durdurur ve servisi kapatır.

`time_estimate_usable=true` ve `time_estimated_utc` null değilse hava durumu göstergesi için tahmini UTC alın. `time_quality` = GNSS_FIX_TIME / NMEA_TIME_UNVERIFIED / HOLDOVER / UNAVAILABLE. `time_source` = GPS_MONOTONIC / NMEA_MONOTONIC / UNAVAILABLE. `time_anchor_origin` GPS_FIX/RMC_A/RMC_V/ZDA olabilir. Mevcut 1024 haftalık rollover düzeltmesi, 2026–2044 takvim penceresi varsayımıyla yapılır; duvar saati fallback'i yoktur. Fix 60 s, NMEA 10 s, aynı boot'ta holdover en fazla 1 saat politika limitleridir; bunlar hassasiyet garantisi değildir. `time_is_authoritative_utc=false`, `time_accuracy_bound_ms=null`, `time_last_verified_sync_age_ms=null`. Fix yokken bile NMEA tahmini kullanılabilir; Pi sistem saatini körlemesine değiştirmeyin. Tahmin yoksa zamanı bilinmiyor/eskimiş gösterin.

Konum: `position` nesnesini kullanın. `running=true`, `gps_provider_enabled=true`, `position.valid=true`, `position.state=VALID`, `source=GPS_PROVIDER`, sonlu enlem [-90,90], boylam [-180,180], pozitif `accuracy_m` ve `fix_age_ms` 0–120000 olmalı. Pi daha sıkı yaş/doğruluk sınırı koyabilir. `NO_FIX`, `STALE`, `STOPPED`, `PROVIDER_DISABLED` kullanılabilir koordinat değildir; null değerleri 0'a çevirmeyin. 0,0 gerçek bir koordinat olabilir. Koordinatlar saklanmaz; NMEA konum fallback yoktur. Konum doğruluğu sağlayıcı tahminidir; UTC doğruluğunu kanıtlamaz. Şehir eşleştirmesi Pi'de yapılır. v10 eski v09 özel zaman anchor'ını taşımaz. Eski v09 paketini birlikte çalıştırmayın. Kaynaktaki `gps_acceptance.py` FM 7r8 (versionCode 15) ve GPS v10 (versionCode 11) paketlerini kontrol eder; kabul testi öncesinde servisleri durdurun ve [GPS README](../android/gps/README.md) koşullarını izleyin.

## 6. Frekans seçimi (Pi politikası)

LUT (Look-Up Table), konumdan uygun verici/frekans adaylarını bulmak için kullanılan arama tablosudur. Bu karar host tarafına aittir.

İlk açılışta geçerli GPS yoksa 103000 kHz. Geçerli fix varsa çevrimdışı MGM verici LUT'undan aday seçin. Çalışan istasyonu GPS geçici kaybında gereksiz değiştirmeyin. SNR kötüleşirse birkaç ölçümle doğrulayın, MGM adaylarını tekilleştirip sırayla deneyin; yüksek SNR tek başına doğru yayın demek değildir. Kayan PS parçalarını birleştirerek MGM kimliğini kontrol edin; PI mevcutsa ek kanıt olarak kullanın. Eşik ve bekleme süreleri Pi politikasıdır, kalibre edilmemiştir. LUT bu pakette yoktur.

AF isteğe bağlı, varsayılan kapalı; FM/RDS açık ve hazırken `fm af_on`, `fm_dump`; `fm status`, `fm_dump` ile `fm.af_enabled=true` kontrol edin. `fm af_off` kapatır, `fm af_cancel` geçiş iptal isteği gönderir. Her komutun yanıtını doğrulayın. `fm.af_status_error` ve null bayrak sorgu hatasına işaret edebilir. Tune/reset sonrası AF durumunu yeniden okuyun; tercih kalıcı değildir. `af_started` ve `af_received` olaylarını izleyin; ikincisi tek frekans bildirir, tam liste değildir. Gerçek geçiş saha testi yapılmadı. Kanal değişimi gözlenirse yeni frekans ve RDS kimliğini doğrulayın, PCM segmentini ayırın. AF kapalı LUT yöntemi bağımsız fallback olarak kalır.

Frekans değiştirme, FM start/stop ve analog çıkış komutları aktif dijital oturumu durdurabilir. Önce pipeline segmentini kapatın, `audio_stream_stop` ile STOPPED/temizliği doğrulayın, tune + rds_on + status; sonra yeni stream başlatın. Eski stream port/token/session bilgisini tekrar kullanmayın.

## 7. USB PCM streaming (FMP1)

**FMP1 (FM Packet Protocol v1)**, kendi PCM (Pulse Code Modulation) bloklarımızı bir TCP byte akışında taşımak için geliştirdiğimiz protokoldür. Telefon `AudioRecord` ile FM_RX (9) kaynağını okur; ayrı ağ iş parçacığı veriyi TCP soketine yazar. `adb forward` bilgisayarın loopback portunu telefonun loopback portuna bağlar; USB üzerinden ses aktarımı için Wi-Fi gerekmez. Token + session kimliği el sıkışmasından sonra her blok 12 byte başlık ve ses örnekleri içerir. Frame numarası kayıp örneklerin fark edilmesini sağlar. [FMP1 teknik açıklaması](architecture.md#fmp1-ses-protokolü).

FM açık, anten bağlı, yerel kayıt durmuş olmalı. Kısa fiziksel test için repo içindeki `Fatih/android/fm/fm_stream.py` dosyasını kullanın. Script mevcut FM servisini açmaz; önce yukarıdaki adımlar gerekir. 5–3600 saniye test eder, çıktı WAV ve JSON'dur.

```bash
python3 Fatih/android/fm/fm_stream.py --adb adb --serial "$SERIAL" \
  --seconds 60 --out FM_r8_capture.wav
```

Bu tanılama istemcisidir; sürekli üretim stream tüketicisi değildir. Pi uygulaması şu protokolü kullanır:

```bash
fm audio_stream_start
fm_dump
# RUNNING / mode=stream; digital_audio.port değerini alın.
PHONE_PORT=59394  # yalnızca gerçek testten örnek; canlı değeri kullan!
adb -s "$SERIAL" forward tcp:0 "tcp:$PHONE_PORT"
# Komutun stdout'u dinamik host portudur.
```

`digital_audio.session_id`, `port`, `token` (32 hex), `sample_rate=44100`, `channels=2`, `bits_per_sample=16`, `encoding=PCM_S16LE`, `source=9` doğrulanır. TCP 127.0.0.1:HOST_PORT üzerinden socket açın; token + LF (ASCII) gönderin. Tam olarak `FMP1 <session_id>\n` (ASCII) yanıtını okuyun. Her blok: 8 byte signed big-endian first_frame + 4 byte unsigned big-endian payload byte sayısı (`struct.Struct('!qI')`), sonra n byte little-endian interleaved stereo PCM16. 0 < n <=8192 ve n%4=0; TCP read sınırları frame sınırı değildir, exact-read kullanın. Frame sayısı n/4, sonraki beklenen first_frame önceki first+n/4. İlk blok sıfırdan başlamayabilir. Geri giden sıra veya gap, segment kaybı olarak raporlanır; sessizlikle gizlemeyin. 176.400 byte/s (~635 MB/saat). STT gerektiriyorsa Pi tarafında mono/16 kHz'e resample edin. Alıcıdan gelen veriyi tüketirken arka planda sınırlı buffer ve STT kuyruğu kullanın.

Oturum sağlık alanları: state IDLE/STARTING/RUNNING/STALLED/STOPPING/STOPPED/ERROR, last_read_age_ms, error, cleanup_unconfirmed, captured_frames, handed_to_sink_frames, dropped_frames, no_sink_frames, queued_frames, in_flight_frames, stream_connected. `handed_to_sink` istemcinin aldığına dair ACK değildir. 0 sıra boşluğu native AudioRecord kaybı olmadığını kanıtlamaz. Token loglanmamalı. ADB forwarding yalnızca yerel erişim için, portu ağa yayımlamayın.

Normal kapanış: tüketiciyi durdur, stream socket'i kapat, stop isteğini doğrula; ardından yalnızca oluşturduğunuz forward'ı kaldırın. `ECONNRESET` veya `EPIPE` kapanışta görülebilir; sürekli transfer sırasında aynı hata kayıp/bağlantı arızasıdır.

```bash
fm audio_stream_stop
fm_dump
# state=STOPPED ve cleanup_unconfirmed=false olmalı.
# HOST_PORT değişkeni daha önce dönen kendi host portudur.
adb -s "$SERIAL" forward --remove "tcp:$HOST_PORT"
```

## 8. Recovery / hata durumları

Tek Pi donanım yöneticisi komutları sıraya koyar. ADB koparsa otomatik yeni start göndermeyin. Pipeline'ı DEGRADED olarak işaretleyin; eski socket/segmenti kapatın. Beklemeli tekrar bağlantı kontrolü (örnek 2, 5, 10, 30 s üst sınır; Pi tasarım önerisi) ve kimlik karşılaştırması yapın.

```bash
adb devices -l
adb -s "$SERIAL" get-state
adb -s "$SERIAL" shell cat /proc/sys/kernel/random/boot_id
adb -s "$SERIAL" shell dumpsys activity service "$FM"
adb -s "$SERIAL" shell dumpsys activity service "$GPS"
adb -s "$SERIAL" forward --list
```

ADB stabil ve doğru cihaz ise snapshot inceleyin. Servis mevcut, FM açık, stream yoksa yeniden FM start gerekmez. `FM service snapshot absent` / No services match ise önce FM start ve ACK; GPS servisi yok/running=false ise GPS start. ADB stabilken, eski stream RUNNING/STALLED/ERROR veya sonucu belirsiz ise `fm audio_digital_stop` ve dump ile STOPPED (veya hiç oturum yoksa IDLE), cleanup_unconfirmed=false (alan varsa) doğrulayın. Yerel kayıt aktifse önce durumunu koruyup kullanıcı/politika ile sonlandırın; otomatik kayıt silmeyin. `STOP_UNCONFIRMED` veya cleanup_unconfirmed=true ise yeniden stream başlatmayın. FM Binder hatasında kontrollü stop/start, yeniden frekans ve RDS doğrulaması; sık tekrar/hata halinde manuel müdahale. GPS running ve tahmin geçerliyse restart etmeyin. Yeni session/boot değişiminde eski anchor, socket ve event sıralama varsayımlarını geçersiz kılın; journal event_id dedup devam eder.

```bash
fm audio_digital_stop
fm_dump
# Yalnızca gerektiğinde ve temiz kapanış doğrulandıysa:
fm stop
fm_dump
fm start
fm_dump
fm tune --el frequency_khz 103000
fm_dump
fm rds_on
fm_dump
# Ardından yeni audio_stream_start ve yeni port/token.
```

Sistem tanısı için `adb -s "$SERIAL" logcat -d -s AndroidRuntime:E` ve `adb -s "$SERIAL" shell dumpsys battery`. USB kopması sistem reboot kanıtı değildir. `pm disable-user`, `pm clear`, otomatik uninstall, reboot, USB reset veya ortak ADB server'ı kill etme otomatik recovery adımı değildir. Force-stop son çare olarak manuel müdahale; aktif kayıt/journal/servis durumu korunarak karar verilir. Uzun süreli reconnect/power-loss senaryoları Pi üzerinde kabul testi gerektirir.

## 9. Tam FM komut referansı (cheatsheet dışında)

`start`, `stop`, `tune --el frequency_khz N`, `rds_on`, `rds_off`, `listen`, `ack --el ack_seq N`, `status`, `ping`, `volume --el volume N`, `audio_speaker` / `audio_phone_speaker`, `audio_headset` / `audio_wired_headset`, `audio_stream_start`, `audio_stream_stop`, `audio_digital_stop`, `audio_record_start`, `audio_record_stop`, `audio_record_save --es recording_id UUID [--es filename NAME]`. `af_on`, `af_off`, `af_cancel` da desteklenir. `audio_bluetooth` kaldırılmış; BLUETOOTH_MODE_REMOVED döner. FM volume 0..cihazın bildirdiği max_volume_raw; analog route doğrulaması fiziksel değildir.

Yerel kayıt (Pi ana kullanımına dahil değil): start/stop sonrası `digital_audio.recording_pending` içinden recording_id ve default_name; dosya adını belirtmezsen varsayılan kullanılır. UI'da isim sorulur. Örnek:

```bash
fm audio_record_start
fm_dump
fm audio_record_stop
fm_dump
# Gerçek recording_id'yi kullanın.
fm audio_record_save --es recording_id "$RECORDING_ID"
fm_dump
adb -s "$SERIAL" pull /sdcard/Music/FMWeather FM_Recordings
```

Varsayılan `yyyy-MM-dd HH-mm-ss - UUID - #000001.wav`; telefon yerel saati, doğrulanmış GPS UTC değil. Üzerine yazma yok. Partial/incomplete dosyaları başarı gibi kullanmayın. Kayıt ve stream aynı anda başlatılamaz. Kaynak kodu `../android/fm/README.md` ayrıntıları içerir.

## 10. Fiziksel kabul ve gerçek örnekler

29 Kasım 2026 cihaz logundan seçilmiş FM alanları (tam JSON değil):

```json
{"bridge_version":"0.7.8","fm":{"on":true,"frequency_khz":103000,"rds_enabled":true,"rds_requested":true,"rds_reception_state":"RECEIVING","af_enabled":false,"snr_raw":23,"rssi_raw":-78},"rds":{"ps":"esi rady","ps_age_ms":322,"last_any_age_ms":322,"rt":null,"pi":null,"ecc":null},"callback_queue_drops":0,"journal_overflow":0}
```

ACK 128 başarılı; sonraki sayfa 129–256. Stream start 16181666 ve stop 16243147 monotonic ms arasında PS olayları var. 60 saniye PCM testinde 2648064 frame, gap_frames=0, stop_confirmed=true; son durumda 2048 dropped_frames ve EPIPE var. Alınan blokların sürekliliği doğrulandı, native kayıp yokluğu veya ses içeriği otomatik doğrulanmadı. GPS v10 gerçek no-fix örneğinde `time_quality=NMEA_TIME_UNVERIFIED`, `time_estimate_usable=true`, `time_is_authoritative_utc=false`, `position.state=NO_FIX`, `position.valid=false`, koordinatlar null. Gerçek koordinat fix ve AF RF geçişi henüz test edilmedi. Yeni fiziksel test yapılmadı.

## 11. Kaynak ve derleme

FM: [kaynak ve README](../android/fm/README.md). GPS: [kaynak ve README](../android/gps/README.md). Derleme adımları repo kökündeki `.github/workflows/` altında. Ayrıca [teknik mimari](architecture.md) ve [derleme/yayınlama](build-and-release.md) belgelerine bakın. Bu kılavuz Pi entegrasyon sözleşmesidir; hazır üretim servisi değildir.
