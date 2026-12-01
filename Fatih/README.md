# FM Weather | Android köprüleri

Raspberry Pi 400 (veya muadili) üzerinde çalışan çevrimdışı meteoroloji projesi için Samsung Galaxy Grand Neo (GT-I9060) donanım erişimi. Android 4.2.2 / API 17 hedeflenir; root gerekmez.

## Bileşenler

| Bileşen | Sürüm | İşlev |
| --- | --- | --- |
| [FM Bridge](android/fm/) | 0.7.8 (7r8) | FM, RDS, AF, USB PCM, WAV kayıt |
| [GPS Bridge](android/gps/) | 0.10.0 (v10) | GPS konumu ve UTC tahmini |

Pi → ADB → Android servisleri; ses, USB üzerinden FMP1 PCM olarak Pi'ye aktarılabilir. AUX/kulaklık anten görevi görür. STT ve meteoroloji çıkarımı bu bileşenin kapsamı dışındadır.

## Başlangıç

1. [GitHub Actions](https://github.com/FatihEdu/idproje1/actions) üzerinden ilgili APK artifact'ını indir.
2. Telefonda USB debugging ve GPS ayarını aç, anteni bağla.
3. `adb devices -l` ile bağlantıyı kontrol et.
4. [Pi hızlı başlangıç](docs/pi-quickstart.md) ve [ADB API rehberi](docs/adb-guide.md) adımlarını uygula.

CI imzası mevcut APK imzasından farklı olabilir. İmza uyuşmazlığında otomatik kaldırma yapma; özel uygulama verileri kaybolabilir.

## Derleme ve test

Repo kökündeki `fatih-fm.yml` ve `fatih-gps.yml` bağımsız çalışır. İlgili kaynak değişiklikleri, pull request veya manuel Actions çalıştırması ile tetiklenir. FM sabitlenmiş API17 araç zincirini, GPS Gradle 8.9 ve SDK 35'i kullanır. APK ve kaynak ZIP çıktıları Actions artifacts olarak yayımlanır. SDK, APK ve özel imzalama anahtarları Git'e eklenmez.

## Doğrulama durumu

29 Kasım 2026 cihaz kayıtlarında FM/RDS, AF açma-kapama, PCM ve ACK gözlemleri başarılı. Yerel WAV kayıt önceki sürümde doğrulandı; r8 yeniden kayıt, gerçek AF geçişi, GPS koordinat fix ve uzun süreli güç/USB kararlılığı henüz doğrulanmadı. GPS UTC tahmini kesin saat kaynağı değildir. Ayrıntılar [ADB rehberinde](docs/adb-guide.md).

Kaynak temeli: FM `63c33c16ba02bb9aef4f389a12679added242be7`, GPS `e688ac5b8b578489acdef048302247369818e0d2`. Java uygulama kaynakları korunmuştur; host araçları, test bağlantıları ve CI yolları monorepo için düzenlenmiştir.
