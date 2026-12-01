# Derleme, test ve APK yayınlama

[← Android köprüleri](../README.md) · [Teknik mimari](architecture.md) · [Terimler sözlüğü](glossary.md)

## CI giriş noktaları

CI (Continuous Integration; sürekli entegrasyon), kod değişikliklerini otomatik test edip derler. CD (Continuous Delivery; sürekli teslim), başarılı derlemenin dağıtılabilir APK olarak sunulmasıdır. GitHub Actions bu iş akışlarını (workflow) yürütür; job bir iş grubu, runner işi çalıştıran ortamdır. PR (Pull Request) değişiklik birleştirme isteği, artifact belirli çalıştırmanın saklanan çıktısıdır.

[FM workflow](../../.github/workflows/fatih-fm.yml) ve [GPS workflow](../../.github/workflows/fatih-gps.yml) bağımsızdır. GitHub workflow YAML dosyaları repo kökündeki `.github/workflows/` altında kalır.

| Olay | Build/test | Release yayını |
| --- | --- | --- |
| main push: ilgili Android dizininde Markdown dışı değişiklik veya kendi YAML değişir | Evet | Başarılıysa |
| main hedefli PR: aynı path filtresi | Evet | Hayır |
| workflow_dispatch | Evet | Yalnız main ve başarı |
| Fatih/README.md, Fatih/docs/, yalnız bileşen Markdown dosyaları veya diğer ekip dizinleri değişir | Tek başına hayır | Hayır |

Her iki workflow da `push` ve `pull_request` için `!Fatih/android/<bileşen>/**/*.md` negatif path filtresi içerir. Yalnız Markdown değişiklikleri ile `Fatih/docs/assets/` altındaki SVG değişiklikleri build tetiklemez; aynı commit içinde ilgili Java/Python/test/Gradle veya YAML değişikliği varsa build çalışır. Manuel tetikleme bu path filtresinden bağımsızdır. GitHub path filtrelerinin diff sınırları ve istisnaları geçerlidir. Release oluşturmak veya güncellemek başlı başına bu workflow'ların trigger'ı değildir. Normal build job'ları `contents: read`, ayrı publish job'ları `contents: write` kullanır.

## FM derlemesi

SDK (Software Development Kit) Android geliştirme araç setidir; JDK (Java Development Kit) Java geliştirme araç setidir. ECJ (Eclipse Compiler for Java) Java derleyicisidir. Stub, gerçek cihaz implementasyonu yerine derleme sırasında API imzalarını sağlayan sınıftır. DEX (Dalvik Executable) Android bytecode biçimidir. APK (Android Package) kurulabilir pakettir. Ayrıntılar [derleme sözlüğünde](glossary.md#derleme-ve-dağıtım).

FM, gerçek API17 Android stublarına karşı ECJ 3.33.0 ile Java 7 kaynak kodu derler. JDK 17 runtime, Platform 17 ve Build-Tools 35 kullanılır. [`android-toolchain.lock.json`](../android/fm/third_party/android-toolchain.lock.json) indirme URL'lerini, SHA-256 ve lisans bilgilerini içerir. SDK ve ECJ repo içinde dağıtılmaz.

Linux ortamında repo kökünden:

```bash
cd Fatih/android/fm
python3 scripts/offline-assets/fetch_android_toolchain.py /tmp/fm-toolchain --accept-sdk-license
LC_ALL=C.UTF-8 python3 scripts/test_android_state.py --ecj /tmp/fm-toolchain/ecj-3.33.0.jar
python3 -m unittest discover -s tests -p 'test*_stream.py' -v
python3 scripts/build_android.py \
  --android-jar /tmp/fm-toolchain/sdk/android-4.2.2/android.jar \
  --build-tools /tmp/fm-toolchain/sdk/android-15 \
  --ecj /tmp/fm-toolchain/ecj-3.33.0.jar
```

SDK lisansını kabul etmeden önce koşullarını inceleyin. Yol adları toolchain arşivinin gerçek dizin adlarıdır. İşlem sırası: icon-history doğrulaması → AAPT2 resource compile/link → ECJ Java → D8 min-api 17 → DEX035 başlık denetimi → zipalign → APK v1 imza → apksigner verify → badging. Çıktı `android/fm-bridge/build/FMWeather_Bridge_0.7r8_API17.apk`. İkon geçmişi bir test/kimlik doğrulama verisidir; farklı sürüm için ayrı ikon hash kuralı build script'inde uygulanır.

## GPS derlemesi

GPS Gradle 8.9 / Android Gradle Plugin 8.7.3 / JDK 17 kullanır. compileSdk 35, minSdk ve targetSdk 17; Java source/target 1.7. Android SDK ve bağımlılıkların kurulu olduğu ortam gerekir.

```bash
cd Fatih/android/gps
python3 -m unittest discover -s tests -v
gradle --no-daemon :app:assembleDebug
```

Java doğrulayıcı, clock policy ve konum testlerinin tam `javac`/`java` komutları [GPS workflow](../../.github/workflows/fatih-gps.yml) içindedir. Çıktı `app/build/outputs/apk/debug/app-debug.apk`.

## Test matrisi

| Bileşen | Test | Kapsam |
| --- | --- | --- |
| FM | `LiveStateTest`, `RdsStateTest`, `RdsExtendedTest` | Canlı gözlem, RDS geçerliliği, genişletilmiş callback verileri |
| FM | `PcmQueueTest` | Sınırlı tampon ve sıra muhasebesi |
| FM | `RadioAudioTest`, `VolumeControlTest` | Ses yönlendirme ve seviye kontrol mantığı |
| FM | `RecordingFileTest` | WAV kayıt dosyası davranışı |
| FM | `test_fm_stream.py` | FMP1 Python wire parser |
| GPS | `GpsFixValidator`, `GpsIntervalValidator`, `NmeaTimeParser` | Java doğrulayıcıların kendi test giriş noktaları |
| GPS | `ClockPolicyTest` | Zaman seçimi, rollover, holdover, `v08_15min_rmc_snapshot_replay.tsv` replay |
| GPS | `PositionStateTest` | Konum geçerliliği ve yaşam döngüsü |
| GPS | `test_gps_acceptance.py`, `test_gps_time_client.py` | Host kabul betiği ve ADB istemcisi |

CI sonucu gerçek donanımın FM/GPS işlevselliğini veya sürekli RF/USB alımını kanıtlamaz. 1 Aralık 2026, `8e299c6` üzerinden [FM run](https://github.com/FatihEdu/idproje1/actions/runs/46659373200) ve [GPS run](https://github.com/FatihEdu/idproje1/actions/runs/46659373242) build ve publish başarılı. Yeni fiziksel test yapılmamıştır.

## Kalıcı release

Release, GitHub üzerinde dağıtım için tutulan sürüm kaydı; asset bu kayda eklenen dosyadır. Tag bir Git referansıdır, tek başına değiştirilebilir asset'in kaynak commit'ini göstermez. SHA-256 (Secure Hash Algorithm, 256 bit) dosyanın byte içeriğinden deterministik özet çıkarır. Aynı özet karşılaştırması tekrar yüklemeyi önlemek için kullanılır; imza doğrulamasının yerine geçmez.

[android-latest](https://github.com/FatihEdu/idproje1/releases/tag/android-latest) tek, değiştirilebilir bir pre-release'dir; projenin toplu resmî sürümü değildir. Her build için yeni release oluşturulmaz. FM/GPS APK'ları aynı release'de ayrı isimlerle tutulur.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/ci-release-pipeline-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/ci-release-pipeline.svg">
  <img alt="Build, test, main yayın koşulu ve SHA-256 karşılaştırması" src="assets/ci-release-pipeline.svg">
</picture>

Publish job'u kendi build artifact'ını indirir, sabit release adına kopyalar ve dosyanın boş olmadığını denetler. `gh api` ile release bilgisi okunur; digest yoksa eski asset indirilerek hash hesaplanır. API hatası yok asset olarak kabul edilmez. Aynı hash'te `exit 0` ile yayın atlanır; farklı/eksik dosyada `gh release upload --clobber` kullanılır. Her bileşenin kendi concurrency grubu vardır; ikisi ayrı asset'leri değiştirir. Release önceden oluşturulmuş olmalıdır.

| Kalıcı asset | Build artifact içindeki dosya |
| --- | --- |
| [FM-Bridge-GrandNeo-API17.apk](https://github.com/FatihEdu/idproje1/releases/download/android-latest/FM-Bridge-GrandNeo-API17.apk) | FMWeather_Bridge_0.7r8_API17.apk |
| [GPS-Bridge-API17.apk](https://github.com/FatihEdu/idproje1/releases/download/android-latest/GPS-Bridge-API17.apk) | app-debug.apk |

Kaynak ZIP'ler geçici Actions artifact olarak kalır. Release sayfasındaki otomatik Source code ZIP/TAR dosyaları tag'in işaret ettiği kaynak snapshot'ıdır; sonraki APK güncellemeleri tag'i ilerletmez. Kesin derleme kaynağı için ilgili Actions run commit ve kaynak artifact kullanılmalıdır.

### Elle yeniden derleme ve doğrulama

```bash
# Codespace / repo kökü, yetkili GitHub CLI oturumu
gh workflow run fatih-fm.yml --ref main
gh workflow run fatih-gps.yml --ref main
gh run list --limit 5
gh release view android-latest
```

İndirilen APK'nın SHA-256 değerini `sha256sum DOSYA.apk` ile, Windows PowerShell'de `Get-FileHash DOSYA.apk -Algorithm SHA256` ile ölçebilirsiniz. GitHub'ın sağladığı güncel asset digest ile karşılaştırın:

```bash
gh api repos/FatihEdu/idproje1/releases/tags/android-latest \
  --jq '.assets[] | {name, size, digest}'
```

Hash bütünlük kontrolüdür; uygulama imzasının kimliğini veya kaynak kodun güvenilirliğini tek başına kanıtlamaz. APK sertifikası için Android Build-Tools `apksigner verify --print-certs DOSYA.apk` kullanılabilir.

## Bilinen sınırlamalar ve bakım

- FM varsayılanı `private/dev-signing.jks` yoksa yeni geliştirme anahtarı üretir; script ayrıca `--keystore` kabul eder. GPS debug imzası kullanır. Temiz CI runner'larında imza değişebilir. Kalıcı imzalama anahtarları repo dışında saklanmalı; üretim geçişi ayrı planlanmalıdır.
- ZIP timestamp ve imzalama gibi nedenlerle aynı kaynak koddan farklı APK hash'i çıkabilir. SHA kontrolü birebir aynı dosyanın yeniden yüklenmesini önler, kaynak değişikliğini veya derlemeyi değil.
- `--clobber` atomik değildir: eski asset silindikten sonra upload başarısız olabilir. Yeni immutable release ayarı açılırsa asset güncellemesi çalışmayabilir. Aynı bileşenin farklı commit'lerden gelen build'lerinin sırası için concurrency tam bir kaynak sıralama garantisi değildir.
- İlk yayın CI'da doğrulandı. Aynı APK hash'iyle gerçek no-op testi ve kalıcı imzalama henüz doğrulanmadı. Kurulu uygulama ile imza uyuşmazlığında otomatik uninstall yapılmamalıdır.
- Yerel dosya, APK, SDK, keystore, ses kaydı, token, cihaz seri numarası ve tanılama logları yanlışlıkla Git'e eklenmemelidir. Özellikle `git add` işlemlerinde hedef dosyaları seçin; yerel ignore kuralları başka geliştiricilerle otomatik paylaşılmaz.
