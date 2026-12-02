# FM Weather Bridge

**0.7.8 (7r8) · Android 4.2.2 / API 17**

FM (Frequency Modulation; frekans modülasyonu) alıcısını Android Debug Bridge (ADB) ile USB üzerinden yönetir. ADB, bilgisayardan Android servisine komut göndermeyi, durum okumayı ve port yönlendirmeyi sağlar. RDS (Radio Data System) ile istasyon yan verilerini okur; PCM (Pulse Code Modulation) biçimindeki sıkıştırılmamış sesi USB üzerinden aktarabilir veya WAV dosyası olarak telefona kaydedebilir. Bluetooth playback desteklenmez. Kurulum ve tam komut sözleşmesi: [ADB rehberi](../../docs/adb-guide.md).

**[Güncel FM APK dosyasını indir](https://github.com/FatihEdu/idproje1/releases/download/android-latest/FM-Bridge-GrandNeo-API17.apk)** · [Ana README](../../README.md) · [Teknik mimari](../../docs/architecture.md#fm-donanım-katmanı) · [Derleme ve yayınlama](../../docs/build-and-release.md) · [Terimler sözlüğü](../../docs/glossary.md)

Binder, Android süreçleri arasındaki iletişim mekanizmasıdır. Samsung'un FM servisine bu mekanizma üzerinden istek göndeririz; HAL (Hardware Abstraction Layer) ses donanımını soyutlayan üretici katmanıdır. FM_RX (9) özel ses kaynağı `AudioRecord` ile okunur.

> [!IMPORTANT]
> FM donanım işlemleri GT-I9060 / API 17 ile sınırlıdır. Standart Android FM API değildir; Samsung `FMPlayer`, özel Binder transaction kodları ve ses yönlendirmesine bağımlıdır. Kurulumda imza uyuşmazlığı yaşanırsa otomatik uninstall yapmayın.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/samsung-binder-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../../docs/assets/samsung-binder.svg">
  <img alt="Samsung FM özel Binder erişimi" src="../../docs/assets/samsung-binder.svg">
</picture>

## Güç tüketimi ve servis yaşam döngüsü

> [!WARNING]
> FM Bridge radyo çalışma tercihi (`desired_running`) açıkken 90 saniyelik `PARTIAL_WAKE_LOCK` kilidini 30 saniyede bir yeniler. Bu, işlemcinin derin uykuya geçmesini engelleyebilir; FM alıcısı, AudioRecord ve dijital aktarım da enerji tüketebilir. FM için kontrollü pil ömrü ölçümü yapılmamıştır. Proje sürekli USB beslemesi varsayar.

FM Bridge 7r8, GPS Bridge v10'dan farklı olarak `BOOT_COMPLETED` receiver'ı içermez. Telefonun normal açılışında kendi boot receiver'ıyla başlatılmaz. Ancak servis `START_STICKY` döndürür; Android servisi yeniden oluşturduğunda veya UI/ADB üzerinden servis yeniden başlatıldığında kalıcı `desired_running` tercihi geri yüklenebilir. USB/ADB bağlantısının kopması tek başına FM donanımını durdurmaz.

- `audio_stream_stop` yalnız dijital ses akışını durdurur. `audio_digital_stop` da dijital ses katmanını durdurur; FM tuner ve köprü wake lock'u için genel kapanış değildir.
- FM kullanılmayacaksa `stop` komutu dijital sesi durdurur, FM gücünü kapatmayı dener, kalıcı çalışma isteğini `false` yapar ve wake lock'u bırakır. Bu komut Android servis sürecinin mutlaka sonlanacağı anlamına gelmez.
- [ADB rehberindeki](../../docs/adb-guide.md) istek sözleşmesiyle `stop` gönderin. Başarılı, eşleşen komut yanıtının ardından taze `status` ile `fm.on=false`, `service.desired_running=false`, `service.wake_lock_held=false` ve dijital katmanın durmuş olduğunu doğrulayın. Durum bilinmiyor veya temizleme belirsizse kapanışı doğrulanmış saymayın.
- V6 sürekli kayıt aracındaki `stop confirmed: True` yalnızca sahip olunan FMP1 oturumunun kapanışını ifade eder; tam FM kapanışı değildir. Başka istemcinin kullanımını kesmemek için araç otomatik genel `stop` göndermez.

## RDS

RDS, ses dışında istasyonun gönderdiği sayısal veridir: PS (Programme Service; istasyon adı), RT (RadioText), PI (Programme Identification), ECC (Extended Country Code), RT+ (RadioText Plus), AF (Alternative Frequencies) ve CT (Clock Time). Callback, Android servisinin olay anında uygulamaya yaptığı çağrıdır. Journal kalıcı olay günlüğü, ACK (Acknowledgment) ise host tarafının kalıcı kaydı tamamladıktan sonra verdiği onaydır.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/rds-event-lifecycle-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../../docs/assets/rds-event-lifecycle.svg">
  <img alt="RDS olaylarının kalıcı kayıt ve ACK sırası" src="../../docs/assets/rds-event-lifecycle.svg">
</picture>
- FM kapalıyken rds_on/off yalnızca istenen tercihi değiştirir. Donanıma RDS açma işlemi gönderilmez. FM start/restore ve tune, istenen RDS açık ise donanımda OFF -> ON döngüsü ve bayrak readback yapar. rds_on açık bayrakta dahi aynı döngüyü yapar. Başarısız işlem veri kabul kapısını kapatır. Durum callback'leri journal'a yazılır; gecikmiş lifecycle callback'leri artık kabul kapısını değiştirmez. Otomatik tekrarlı recovery yok: Pi gerektiğinde rds_on gönderir.
- `fm.rds_enabled`: gerçek Samsung bayrağı (FM kapalıyken bayrak eski olabilir). `fm.rds_requested`: kayıtlı istek. `fm.rds_reception_state`: FM_OFF / DISABLED / NOT_ARMED / WAITING / RECEIVING / STALE (15 saniyeden eski son kabul edilmiş callback). RECEIVING bir callback gözlemi, kesintisiz RDS veya tüm grupların alımı garantisi değildir.
- Eski PS, RT, content_age_ms alanları korunur. `ps_age_ms`, `rt_age_ms`, `rt_plus_tags`, `rt_plus_age_ms`, `pi`, `ecc`, `pi_age_ms`, `ecc_age_ms`, `af_started_age_ms`, `af_received_frequency_khz`, `af_received_age_ms`, `last_any_age_ms` eklendi. Yaşlar monotonic ms, yoksa null. `last_any` kabul edilen PS/RT (boş callback dahil), RT+, PI/ECC ve AF callback'lerini kapsar; RDS aç/kapa olayını kapsamaz. Geçmiş olaylar journal'da kalır. Tune veya RDS reset'te canlı alanlar temizlenir. Gözlenen otomatik kanal değişiminde istasyona bağlı alanlar temizlenir, son AF olayı korunur. 15 saniyelik gösterge bir heuristik, sabit PS ve seyrek PI/ECC daha eski olabilir. RDS kapalı veya status ile kanal uyuşmazsa canlı değerler null. UI son alınan değeri yaşla gösterir; eski değer işaretlenir.
- RT+ altı ham int olarak tutulur, yorumlanmaz. PI/ECC ve RT+ callback'lerinde frekans argümanı yok; istasyon aidiyeti kesin değildir. PS/RT frekansı uyuşmayan callback canlı veriyi güncellemez, ham olay geçmişte yine bulunabilir. `af_received` tek frekans bildirimi; listeden alınan alternatif mi, geçiş sonucu mu henüz cihazda doğrulanmadı. `af_list`, `ct`, raw RDS blocks: bu Binder arayüzünde bulunmadı; null/unsupported. CT kesin saat kaynağı olarak sunulmaz.

## AF

AF (Alternative Frequencies), aynı programın başka bir yayın frekansına geçebilmesini sağlayan RDS özelliğidir; yalnız açma/kapatma bayrağı gerçek RF (Radio Frequency; radyo frekansı) geçişini kanıtlamaz.
Orijinal GT-I9060 `framework2.odex` içindeki IFMPlayer$Stub$Proxy incelendi: enableAF 23, disableAF 24, isAFEnable 29, cancelAFSwitching 30 (void/void/boolean/void). IFMEventListener onAFStarted 14, onAFReceived 15 (long). Tam AF listesi/ham RDS blok metodu görünmüyor. OEM dosyası dağıtılmaz. AF otomatik açılmaz, tercih kalıcı yapılmadı; tuner reset/tune sonrası bayrağı sorgula. AF açmak için FM/RDS açık ve veri kabul kapısı hazır olmalı. `af_on` ve `af_off` readback doğrular, `af_cancel` iptal isteğinin gönderildiğini doğrular; gerçek RF geçişi doğrulanmış değildir. `fm.af_enabled` null ise sorgu başarısız olabilir, `fm.af_status_error` ayrıntı verir. Durum yaşı mevcut `status_age_ms` ile aynı.

ADB örnekleri (her istekte benzersiz request_id ve sequence):
```
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action start --es request_id r8_start_1 --ei sequence 1
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action rds_on --es request_id r8_rds_2 --ei sequence 2
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action af_on --es request_id r8_af_3 --ei sequence 3
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action status --es request_id r8_status_4 --ei sequence 4
adb shell dumpsys activity service com.fmweather.grandneo.bridge07/.FmService
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action af_cancel --es request_id r8_cancel_5 --ei sequence 5
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action af_off --es request_id r8_af_off_6 --ei sequence 6
```

## Kayıt

WAV (Waveform Audio File Format), PCM örneklerini ve ses biçimini tarif eden bir dosya başlığını birlikte saklar. Yerel kayıt telefonun depolamasına yazılır; canlı stream ise dosya oluşturma zorunluluğu olmayan ayrı bir moddur.
- FM açık, anten takılı, WAV kaydı başlat → Kaydı durdur → dosya adını onayla/değiştir. Sonra seçilirse bekleyen kayıt saklanır; kayıt düğmesi veya uygulamayı yeniden açmak adlandırmayı tekrar sunar. Başka kayıt açmadan önce bekleyen kaydı adlandır.
- FM_RX (9), 44100 Hz, stereo PCM16 WAV. Kayıt ve stream aynı anda kullanılmaz; mod değişikliği diğer aktif dijital modu sessizce kapatmaz, DIGITAL_MODE_BUSY döndürür. Mevcut FM stop/tune/analog çıkış komutları dijital oturumu sonlandırabilir; kayıt bitince adlandırma bekler.
- Dosya: Android ortak depolama alanı `Music/FMWeather/`. Varsayılan isim kayıt başlangıcında telefonun yerel takvim saatiyle `yyyy-MM-dd HH-mm-ss - UUID - #000001.wav`. Bu tarih GPS doğrulaması değildir. Sayaç uygulama kurulumuna bağlıdır; kaldırıp kurunca sıfırlanabilir, UUID benzersizliği korur. Numaralar başarısız başlangıçlarda atlanabilir.
- Normal kapanışta WAV başlığı tamamlanır, fsync yapılır ve `.pending-` ile isim onayı beklenir. Hata ile tamamlanabilen kayıt `.partial-` olarak bekler. Zorla kapatma/elektrik kesintisi/başlık veya yazma hatasında `.incomplete-*.part` kalabilir; bu dosyalar başarılı WAV olarak sunulmaz, otomatik silinmez. Kayıt sırasında disk yazımı capture thread'indedir; depolama gecikmesi ve native AudioRecord kayıpları kesin ölçülemez. Tek WAV RIFF boyutu yaklaşık 4 GiB ile sınırlı; dolu disk/hata görünür. Normal `STOPPED` ve pending alanı birlikte kontrol edilmeli.
- Uygulama kapansa da arka plan servisi kayıt tutabilir; kayıt otomatik reboot sonrası devam etmez. Ortak depolama kayıtları uygulama kaldırıldığında normalde korunur; önemli kayıtları ayrıca yedekle.

## ADB
Her komutun request_id benzersiz ve sequence >=0 olmalı. Komut yanıtını `responses` dizisinden ID/action/sequence eşleştirerek doğrula. Aşağıdaki örnekler benzersiz ID'ler içerir; tekrar çalıştırırken değiştir.

```
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action start --es request_id r8_record_start_1 --ei sequence 1
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action audio_record_start --es request_id r8_record_begin_2 --ei sequence 2
adb shell dumpsys activity service com.fmweather.grandneo.bridge07/.FmService
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action audio_record_stop --es request_id r8_record_stop_3 --ei sequence 3
adb shell dumpsys activity service com.fmweather.grandneo.bridge07/.FmService
```
`FMWEATHER_JSON:` içindeki `digital_audio.recording_pending.recording_id` değerini kullan. Varsayılan adı onaylamak için filename vermeyin:
```
adb shell am startservice --user 0 -n com.fmweather.grandneo.bridge07/.FmService --es action audio_record_save --es request_id r8_record_save_4 --ei sequence 4 --es recording_id UUID_BURAYA
```
Özel isim için ekle `--es filename radyo_kaydi.wav`; boşluklu isimlerin shell quoting'i host'a bağlıdır, UI ile de değiştirilebilir. Dosya adı/path traversal/geçersiz karakter ve mevcut hedef çakışması reddedilir. `last_saved_recording` tam yolunu verir (bu son-yol bilgisi process içi; dosya kalıcıdır); `recording_directory`, `recording_incomplete_count`, `recording_frames`, `recording_store_error` durum alanları. `recording_pending` null değilse isim onayı gerekir. `partial=true` ise kayıt eksik olabilir. 
```
adb pull /sdcard/Music/FMWeather FM_Recordings
```

## FMP1 protokolü

**FMP1 (FM Packet Protocol v1)** bu proje için geliştirdiğimiz ikili ses protokolüdür. ADB port yönlendirmesi ile telefonun loopback TCP soketine (kendi cihazındaki `127.0.0.1`) bağlanırız. `AudioRecord`'dan okunan PCM önce sınırlı kuyruğa, sonra socket'e yazılır; doğrudan FD aktarımı yapılmaz. FMP1 her ses bloğuna sıra numarası ve uzunluk ekler. Bu sayede alıcı blok sınırlarını ve frame boşluklarını kontrol edebilir. Handshake oturumun token ve kimlik ile doğrulanmasıdır; PCM frame bir örnekleme anındaki tüm kanallardır. [Terimlerin ayrıntıları](../../docs/glossary.md#ses-ve-taşıma).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/fmp1-packet-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../../docs/assets/fmp1-packet.svg">
  <img alt="FMP1 binary blok yapısı" src="../../docs/assets/fmp1-packet.svg">
</picture>

1. `status` ve `dumpsys` → `FMWEATHER_JSON:` → `digital_audio`. `mode=stream`, `state=RUNNING`, `session_id`, `port`, `token` (32 hex char, yerel erişim yetkisi) oku. Token'ı loglama veya dashboard'a yayınlama.
2. `adb -s SERIAL forward tcp:0 tcp:DEVICE_PORT` yerel port döndürür. `127.0.0.1:HOST_PORT` bağlan. Telefonda yalnız loopback TCP dinlenir. DUMP erişimi olmayan uygulamaların bağlantı denemeleri için rastgele oturum token'ı gerekir. Aynı anda tek istemci.
3. ASCII token + LF gönder; sunucu ASCII `FMP1 SESSION_ID\n` döndürür (SESSION_ID gerçek UUID). Her blok: big endian signed int64 `first_frame`, big endian uint32 `payload_bytes`, ardından ham PCM little endian signed 16 bit interleaved L/R 44100 Hz; 4 byte/frame. Payload 4..8192 ve 4'e bölünebilir. Paket uzunluğu/sıra sınırlarını doğrula. Python `fm_stream.chunks` canlı iterator örneği. WAV dosyasına yazmak zorunlu değil; STT tüketicisine aktar. Header ve token protokolü 1; örneklerin cihaz zamanı/UTC'si bu protokole dahil değil. İlk frame başlangıçta kaçırılan örnekleri, sonraki `first_frame - previous_end` bağlantı içi boşlukları gösterir. Reconnect aynı session ise sıra numarasından boşluk hesabı yapılabilir; yeni session ise yeni süreklilik dönemi. STT'ye gap veya session değişimi bildirilmeli, sahte kesintisizlik üretilmemeli.
4. 32 blokluk drop-oldest tampon (~1.49 s en çok, okuma boyuna bağlı); okuyucu bağlantısı yokken PCM birikmez. Native AudioRecord kaybı bu sayaçlarla kesin ölçülemez. `captured_frames = handed_to_sink_frames + dropped_frames + no_sink_frames + queued_frames + in_flight_frames`. `handed_to_sink_frames` yalnızca TCP yazımının tamamlanması; Pi uygulamasının aldığına dair ACK değil. Receiver blokları ayrıca sayar. Bağlantı kesilince client tekrar bağlanabilir; uzun süre yazılamazsa socket kapatılır. Native read/write bloklanması Java tarafından mutlak olarak önlenemez; `STALLED`/`ERROR` veya `cleanup_unconfirmed` görülürse kör retry yapma. Aynı process'te yeni capture başlatmadan önce eski thread'lerin çıktığını kontrol ediyoruz; release hatasında process yeniden başlatma gerekebilir. Token her dijital oturumda yenilenir.
5. Sağlık: `state`, `last_read_age_ms`, `stream_connected`, `error`, `last_client_error`, `cleanup_unconfirmed`, sayaçlar. AudioRecord source 9 ve format doğrulanır. `stop`/`audio_digital_stop` yanıtı başarılıysa `STOPPED` veya `IDLE` beklenir. ADB kesintisinde UI ile güvenli durdurma; Pi yeniden bağlanınca önce durumu sorgular.


Handshake, sayaçlar ve buffer için [FMP1 teknik mimarisi](../../docs/architecture.md#fmp1-ses-protokolü). Referans `fm_stream.py` tanılama istemcisi 5–3600 saniye kabul eder ve WAV/JSON üretir; bu süre FMP1 protokolünün kendi limiti değildir.

## Test ve derleme

`python3 -m unittest discover -s tests -v` ile PCM testleri. API17 APK ve Java regresyonları GitHub Actions üzerinden çalışır. 29 Kasım cihaz testleri ve kalan fiziksel doğrulamalar için [ADB rehberi](../../docs/adb-guide.md#10-fiziksel-kabul-ve-gerçek-örnekler).
