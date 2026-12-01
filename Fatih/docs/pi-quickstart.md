# FM Weather | Pi ADB cheatsheet
FM 0.7.8 + GPS 0.10.0 · GT-I9060/API17 · 29.11.2026

ADB (Android Debug Bridge), Pi'den USB bağlı Android telefonu kontrol etmek ve port yönlendirmek için kullanılır. RDS (Radio Data System) istasyon yan verisi, GPS uydu konumu, PCM (Pulse Code Modulation) ham ses örnekleri, FMP1 (FM Packet Protocol v1) ise proje içi ikili ses aktarım protokolüdür. Terimleri ilk kez görüyorsanız [sözlük](glossary.md) ve [ana README](../README.md) ile başlayın.

Repo kökünden çalıştır. APK dosyalarını [android-latest release](https://github.com/FatihEdu/idproje1/releases/tag/android-latest) üzerinden indir: [FM-Bridge-GrandNeo-API17.apk](https://github.com/FatihEdu/idproje1/releases/download/android-latest/FM-Bridge-GrandNeo-API17.apk) ve [GPS-Bridge-API17.apk](https://github.com/FatihEdu/idproje1/releases/download/android-latest/GPS-Bridge-API17.apk). Zaten kuruluysa yeniden kurma; imza uyuşmazlığında otomatik uninstall yapma. Kurulum için [ADB rehberi](adb-guide.md#2-kurulum-ve-bağlantı).

## 1. Bir kez: bağlantı ve komut yardımcıları (Bash)
```bash
adb devices -l
export SERIAL=YOUR_ADB_SERIAL
FM=com.fmweather.grandneo.bridge07/.FmService
GPS=com.fmweather.grandneo.gpstime.v10/.GpsTimeService
SEQ=0
send() {
  local c="$1" a="$2" id; shift 2
  SEQ=$((SEQ+1)); id=$(cat /proc/sys/kernel/random/uuid)
  echo "$id $SEQ $a"
  timeout 15s adb -s "$SERIAL" shell am startservice --user 0 \
    -n "$c" --es action "$a" --es request_id "$id" \
    --ei sequence "$SEQ" "$@"
}
fm() { send "$FM" "$@"; }
gps() { send "$GPS" "$@"; }
fd() { timeout 15s adb -s "$SERIAL" shell dumpsys activity service "$FM"; }
gd() { timeout 15s adb -s "$SERIAL" shell dumpsys activity service "$GPS"; }
```
Her komuttan sonra ilgili dump: marker FMWEATHER_JSON: / FMGPS_JSON:; responses içinde ID+sequence+action eşleşmeli, ok=true. Sınırlı polling yap. Bir sonraki komuta ancak doğrulama sonrası geç. `Starting service` başarı kanıtı değil. Seri numarası örnek; gerçek cihazı kullan.

## 2. FM, frekans, RDS
```bash
fm start; fd
fm tune --el frequency_khz 103000; fd
fm rds_on; fd
fm status; fd
```
Frekans kHz long (87500–108000, 50 kHz adım). fm.on, frequency_khz, rds_enabled, listener ve status_error kontrolü. RDS: rds.ps/rt, receiving, frequency_khz, content_age_ms; events dizisinde kind=rds_ps_rt ve rds_pi_ecc. Önce olayları Pi'ye kalıcı yaz, sonra ACK (2 örnek seq):
```bash
fm ack --el ack_seq 2; fd
```
Event_id ile dedup; en fazla 128 olay/sayfa, ACK seq dahil siler. Taşma/düşüş sayaçlarını izle.

## 3. GPS zamanı / konum / LUT / AF

UTC ortak zaman referansıdır; fix alıcının konum çözümüdür. LUT (Look-Up Table) verici arama tablosu, AF (Alternative Frequencies) alternatif frekans özelliğidir.
```bash
gps start; gd
gps status; gd
```
UTC: time_estimate_usable=true ise time_estimated_utc + time_quality; kesin UTC değil. Konum: position.valid=true, state=VALID, running/provider açık, fix_age_ms ≤120000, accuracy_m pozitif ise latitude/longitude ile LUT. Fix yoksa başlangıç 103000; çalışan istasyonu koru. SNR kötü ise MGM adaylarını dene ve PS/PI ile kimliği kontrol et. AF isteğe bağlı:
```bash
fm af_on; fd
fm status; fd
fm af_off; fd
```
AF bayrağı fm.af_enabled; gerçek RF geçişi test edilmedi. Tune öncesi stream'i durdur, sonra RDS ve stream'i yeniden aç. RDS yaşları: ps_age_ms, rt_age_ms, pi_age_ms, ecc_age_ms, rt_plus_age_ms, af_started_age_ms, af_received_age_ms, last_any_age_ms. fm.rds_reception_state kontrol et; veri uzun süre yoksa sınırlı `fm rds_on; fd`. 15 s STALE tek başına arıza değil.

## 4. USB ses stream

ADB port yönlendirmesiyle bilgisayarın yerel TCP portu telefonun yerel portuna bağlanır. FMP1, bu akışta PCM bloklarının sıra numarası ve uzunluğunu taşır; ses dosyası oluşması zorunlu değildir. Ayrıntılı [FMP1 sözleşmesi](architecture.md#fmp1-ses-protokolü).
```bash
fm audio_stream_start; fd
# RUNNING, mode=stream; canlı digital_audio.port'u al
PHONE_PORT=59394  # örnek, canlı portla değiştir
HOST_PORT=$(adb -s "$SERIAL" forward tcp:0 "tcp:$PHONE_PORT")
```
Socket: 127.0.0.1:HOST_PORT. digital_audio.token + LF gönder; FMP1 <session_id> + LF doğrula. Blok: big-endian int64 first_frame, uint32 n, n byte PCM_S16LE. n=4'ün katı, 4..8192. 44100 Hz stereo 16-bit; sıra boşluğunu ölç. Token loglama. Tanılama (manuel forward/start yerine, FM açıkken):
```bash
python3 Fatih/android/fm/fm_stream.py --adb adb --serial "$SERIAL" \
  --seconds 60 --out FM_r8_capture.wav
```
Durdurma (kendi socket'ini kapattıktan sonra):
```bash
fm audio_stream_stop; fd
adb -s "$SERIAL" forward --remove "tcp:$HOST_PORT"
```
STOPPED ve cleanup_unconfirmed=false. Test betiği 5–3600 saniye kabul eder, WAV ve JSON üretir; kendi forward'ını temizlemeyi dener. Stop onayı yoksa otomatik tekrar başlatma yapma.

## 5. Recovery
```bash
adb devices -l
adb -s "$SERIAL" get-state
adb -s "$SERIAL" shell cat /proc/sys/kernel/random/boot_id
fd; gd
adb -s "$SERIAL" forward --list
```
ADB koparsa yeni komut yok; socket/segmenti kapat, DEGRADED, beklemeli bağlantı kontrolü. Doğru cihaz ve stabil bağlantıda snapshot karşılaştır. Servis yoksa FM start / GPS start. FM zaten açıksa gereksiz start yok. Belirsiz/bozuk stream'i önce güvenli kapat:
```bash
fm audio_digital_stop; fd
```
STOPPED/IDLE ve temizliği doğrula. Yerel kayıt varsa otomatik bozma. Binder/FM arızasında, yalnız temiz kapanış sonrası gerektiğinde:
```bash
fm stop; fd
fm start; fd
fm tune --el frequency_khz 103000; fd
fm rds_on; fd
# Bölüm 4: yeni stream, yeni session/port/token.
```
GPS running=false ise gps start; gd. STOP_UNCONFIRMED veya cleanup_unconfirmed=true ise yeniden başlatma yok, manuel inceleme. Log: `adb -s "$SERIAL" logcat -d -s AndroidRuntime:E`. Otomatik reboot, pm clear/disable-user, uninstall veya USB reset yok. GPS stop gerekirse `gps stop` (servis kaybolabilir). FM kapatma `fm stop; fd`.
