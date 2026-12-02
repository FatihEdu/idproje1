# FM sürekli kayıt ve saat sinyali yardımcısı — V6.0

Bu yardımcı araç, Grand Neo FM Bridge 0.7.8 (API 17) üzerinden FMP1 PCM verisini alır. Gözetimsiz kayıt, RF telemetrisi, saat sinyali tespiti ve taşıma hatalarından kontrollü kurtarma sağlar. **Nihai ses preprocessor'ı veya doğrulanmış meteoroloji bülteni sınıflandırıcısı değildir.**

## Kurulum ve çalıştırma

Python 3.9+, ADB, FFmpeg (libopus destekli) ve FFprobe gerekir. FM Bridge APK telefonda kurulu ve USB hata ayıklama yetkilendirilmiş olmalıdır. Windows ve Linux test ortamı desteklenir; Raspberry Pi 400 üzerinde fiziksel performans doğrulaması henüz yapılmamıştır. İsteğe bağlı eski VAD modu için `python -m pip install webrtcvad-wheels` gerekir.

1. `adb devices` ile hedef telefonu bulun.
2. Bu dizinde `fm_capture.local.txt` adlı yerel dosyaya yalnız hedef ADB seri numarasını yazın. Bu dosya kişisel olup Git'e eklenmemelidir.
3. `python fm_continuous_capture.py` ile başlatın. `Ctrl+C` ile durdurup kapanış raporunun bitmesini bekleyin.

> [!WARNING]
> `Ctrl+C` ve `stop confirmed: True`, aracın sahip olduğu FMP1 dijital ses oturumunun kapanışını ifade eder. FM tuner ve FM Bridge wake lock'u açık kalabilir; USB bağlantısını kesmek de tam kapanış garantisi değildir. FM artık kullanılmayacaksa, başka istemcinin çalışmadığından emin olduktan sonra [FM köprüsünün genel `stop` komutunu](../../android/fm/README.md#güç-tüketimi-ve-servis-yaşam-döngüsü) ayrıca gönderip taze durumla doğrulayın. GPS Bridge ayrı bir servistir ve bu araç onu durdurmaz.

Varsayılan çıktı, çalışma dizininden bağımsız olarak script yanındaki `captures/` dizinidir. Yerel dosyaları ve çıktıları commit etmeyin. Repo kökündeki `.git/info/exclude` dosyasına şu yerel kuralları ekleyebilirsiniz (bu dosya Git geçmişine girmez):

```gitignore
/Fatih/tools/auxiliary/fm_capture.local.txt
/Fatih/tools/auxiliary/captures/
/Fatih/tools/auxiliary/__pycache__/
```

## Davranış

- Varsayılan 103000 kHz, stereo 44,1 kHz PCM16 giriş; arşiv tek kopya, 48 kbps hedef VBR Opus (kayıplı). `--bitrate 96` daha yüksek kalite hedefi sağlar.
- 40 ms PCM bloklarında 1000, 1022,5 ve 1045 Hz dar bant korelasyonu; 5 kısa + 1 uzun ton ve başlangıç aralığı doğrulanır. Düşük SNR'de de ton taraması sürer. Ton tespiti bülten içeriğini doğrulamaz.
- `time_signals.jsonl`, `rf_metrics.jsonl`, `capture.jsonl` ve segment metadata dosyaları; zamanlar host varış zamanı ve frame konumlarından tahmindir.
- Ham SNR ve RSSI canlı görünür; 15 deneysel eşiktir, kalibre edilmiş dB değeri değildir. `--legacy-vad` eski aday analizini açar; varsayılan kapalıdır.
- ADB/USB taşıma hatalarında tekrar deneme ve kontrollü stop/start; başka aktif istemci, yerel kayıt, belirsiz sahiplik veya disk hatasında güvenli duruş. Telefonu yeniden başlatmaz, sistem paketlerini kapatmaz.
- Windows otomatik sistem uykusu geçici engellenir; elle uyutma, kapak kapatma ve güç kesintisini engellemez. Varsayılan 2 GiB disk rezervi; eski kayıtlar silinmez.
- `--help` seçenekleri gösterir. `--seconds 3600` süreli deney, `--no-recovery` otomatik kurtarmayı kapatır.

## Doğrulama ve sınırlar

`python -m unittest -v` (bu dizinde): 66 test başarılı (Linux test ortamında tekrar çalıştırıldı).

1–2 Aralık 2026, gerçek GT-I9060 ve Windows: V5 oturumunda 776.214.528 frame, V6 ana oturumunda 843.456.512 frame; her ikisinde uygulama seviyesinde tespit edilen eksik frame 0 ve stop doğrulandı. V5 arşivinde 5/5 saat sinyali, ertesi gün V6 canlı deneyinde 5/5 gözlemlenen saat sinyali tespit edildi. 13:00 çevresindeki USB kesintisi nedeniyle o saat kapsama dışıdır; V6 kendiliğinden yeni oturum açtı. İlk kısa V6 oturumu 434.176 frame kaydetti; oturumlar arasında kayıt boşluğu ve ADB forward temizliği uyarısı vardı. Native AudioRecord/HAL kayıpları bu sayaçlarla dışlanamaz. Sonuçlar tüm radyo istasyonları veya alım koşulları için doğruluk garantisi değildir.

Açık işler: bültenin semantik doğrulanması, başlangıç/bitiş sınırları, gürültü azaltma ve STT optimizasyonu, Pi 400 performans/entegrasyon testi, ADB forward temizliği uyarısının incelenmesi.
