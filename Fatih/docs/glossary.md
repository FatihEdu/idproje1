# Teknik terimler ve kısaltmalar

[← Ana README](../README.md) · [Teknik mimari](architecture.md) · [ADB rehberi](adb-guide.md) · [Derleme ve yayınlama](build-and-release.md)

Bu sözlük, Android köprülerini ilk kez inceleyen bir ekip üyesinin teknik dokümantasyonu okuyabilmesi için hazırlanmıştır. Genel tanımın yanında terimin **bu projede ne işe yaradığını ve neyi garanti etmediğini** belirtir. Kodda kullanılan İngilizce isimler korunur. FMP1'in açılımı bu belgeyle proje terminolojisi olarak belirlenmiştir; harici bir standart değildir.

## İçindekiler

- [Android ve kontrol](#android-ve-kontrol)
- [Radyo ve RDS](#radyo-ve-rds)
- [Ses ve taşıma](#ses-ve-taşıma)
- [Konum ve zaman](#konum-ve-zaman)
- [Olaylar ve entegrasyon](#olaylar-ve-entegrasyon)
- [Derleme ve dağıtım](#derleme-ve-dağıtım)

## Android ve kontrol

| Terim | Anlamı ve projedeki karşılığı |
| --- | --- |
| Android | Linux çekirdeği üzerinde çalışan mobil işletim sistemi. İki köprümüz Android uygulaması olarak çalışır. |
| Bridge (köprü) | Bir arayüzü başka bir sistemin erişebileceği biçimde sunan bileşen. Burada telefonun FM/GPS işlevlerini Pi'ye açar; STT veya meteoroloji çıkarımı yapmaz. |
| Host / cihaz | Host, ADB istemcisi ve donanım yöneticisini çalıştıran Pi veya bilgisayardır. Cihaz USB bağlı Android telefondur. |
| ADB — Android Debug Bridge | Android cihazına komut gönderme, dosya aktarımı ve port yönlendirme aracı. Host tarafındaki ADB istemcisi/sunucusu cihazdaki `adbd` ile iletişim kurar. Projede kontrol ve ses tüneli için kullanılır. |
| USB debugging | Android'in ADB üzerinden geliştirici erişimine izin veren ayarı. Root ile aynı şey değildir; yetkili host güvenilir olmalıdır. |
| Shell | Komut yorumlayıcısı/komut çalıştırma ortamı. `adb shell` Android tarafında komut çalıştırır; host Bash ile aynı ortam değildir. |
| Root | Android/Linux'ta ayrıcalıklı kullanıcı erişimi. Uygulamalarımız root gerektirmez; bu, her OEM API'sinin herkese açık olduğu anlamına gelmez. |
| API — Application Programming Interface | Yazılım bileşenleri arasındaki programlama arayüzü. Android API 17, Android 4.2 ailesine karşılık gelir. API seviyesi donanım uyumluluğunu tek başına garanti etmez. |
| OEM — Original Equipment Manufacturer | Cihaz üreticisi. FM tarafında Samsung'a özgü framework ve donanım sözleşmesine bağımlıyız. |
| Framework | Android'in uygulamalara servis ve API sunan yazılım katmanı. Samsung framework'ü standart Android dışında ek FM arayüzleri içerir. |
| IPC — Inter-Process Communication | Ayrı süreçlerin birbirleriyle haberleşmesi. Binder, Android'in IPC mekanizmalarından biridir. |
| Binder | Android süreçler arası nesne/metot çağrısı altyapısı. FM Bridge, Samsung `FMPlayer` servisini Binder ile kullanır. |
| Interface descriptor | Binder arayüzünü tanımlayan metin. Beklenen `IFMPlayer` descriptor'ı eşleşmezse çağrı yapılmaz. |
| Transaction code | Binder üzerinde hangi işlemin çağrıldığını belirleyen sayısal kod. Örneğin FM açma ve frekans ayarlama farklı kodlardır. Bu değerler başka firmware'lerde aynı olmayabilir. |
| Reflection | Sınıf ve metotlara çalışma anında isim üzerinden erişmek. Gizli `ServiceManager` erişiminde kullanılır; izinleri otomatik aşmaz. |
| Callback / listener | Callback, bir olay olduğunda çağrılan fonksiyon; listener bu çağrıları alan kayıtlı nesnedir. RDS ve GPS gözlemleri bu şekilde gelir. |
| HAL — Hardware Abstraction Layer | Donanım soyutlama katmanı. Android ses altyapısını üretici donanımına bağlayan katmandır. Uygulama HAL sürücüsü yazmaz; `AudioRecord` ve OEM servislerini kullanır. |
| Audio policy / routing | Sesin hangi kaynak veya çıkış yolunu kullanacağına ilişkin kurallar. Samsung'a özgü hoparlör, FM ses seviyesi ve mute işlemleri vardır; ayar okuması fiziksel sesin kanıtı değildir. |
| AudioRecord | Android'in ham ses örneği okuma API'si. Bu projede mikrofon yerine Samsung'a özgü 9 numaralı FM_RX kaynağını açar. |
| FM_RX | Samsung'un FM alıcısından dijital ses okumaya yarayan kaynak kodu (9). Genel Android cihazlarında aynı sayının aynı işlevi taşıdığı varsayılmaz. |
| Service / foreground service | Activity ekranından bağımsız çalışan Android bileşeni. Foreground service görünür bildirim ile işletim sistemine uzun süreli iş yaptığını bildirir; öldürülmeye karşı mutlak koruma değildir. |
| Activity / UI | Android ekran bileşeni / kullanıcı arayüzü. DebugActivity manuel kontrol ve tanılama içindir; sürekli ekranda açık olmak gerekmez. |
| Wake lock | Cihazın belirli uyku davranışlarını sınırlayan kilit. Partial wake lock ekran açık olmadan CPU'yu çalışır tutmayı hedefler; güç arızasını önlemez. |
| HandlerThread | Android'in kendi mesaj kuyruğuyla iş çalıştıran ayrı iş parçacığı. Donanım işlemlerini seri yürütmeye yardımcı olur. |
| Intent / extras | Android bileşenine iletilen işlem isteği ve ek alanları. ADB `am startservice` komutunda `--es`, `--ei`, `--el` sırasıyla string, int ve long extra gönderir. |
| dumpsys / DUMP | Android sistem servislerinin tanılama çıktısını sorgulama komutu ve ilgili izin. Köprülerin JSON snapshot'ları `dumpsys activity service` ile okunur. Servis girişleri de manifestte DUMP izniyle korunur. |
| ODEX | Optimize edilmiş Dalvik bytecode dosyası. OEM arayüz sözleşmelerinin incelendiği firmware dosyalarıdır; bu repoda dağıtılmaz. |

Ayrıntılar: [cihaz bağımlılığı ve Binder](architecture.md#cihaz-bağımlılığı-ve-binder), [ADB komut zarfı](adb-guide.md#3-komut-zarfı-ve-yanıt-doğrulama).

## Radyo ve RDS

| Terim | Anlamı ve projedeki karşılığı |
| --- | --- |
| FM — Frequency Modulation | Taşıyıcı frekansının ses bilgisine göre değiştirilmesine dayalı radyo modülasyonu. FM Bridge 87,5–108 MHz aralığında alıcı kontrolü sağlar. |
| RF — Radio Frequency | Radyo frekansı; fiziksel yayın/sinyal katmanıdır. |
| Tuner / tune | Alıcı ve alıcının belirli frekansa ayarlanması. Frekans komutlarında kHz kullanılır (103 MHz = 103000 kHz). |
| AUX / anten | Bu kurulumda kablolu kulaklık veya AUX bağlantısı FM anteni işlevi görür. Dijital ses USB/ADB'den alınabilir, AUX ses girişine gerek yoktur. |
| RDS — Radio Data System | FM yayınındaki istasyonla ilgili dijital yan veriler. RDS açma bayrağı, geçerli veri alındığını tek başına göstermez. |
| PS — Programme Service | İstasyon adı alanı. Boş, eski veya önceki frekansa ait olabilir; güncellik ve frekans kontrol edilir. |
| RT — RadioText | Yayıncının gönderdiği metin. PS'den farklı bir alan ve ayrı gözlem yaşı vardır. |
| PI — Programme Identification | Program kimliği. İstasyon doğrulamasında yardımcıdır; kullanılan callback frekans içermediğinden tek başına kesin doğrulama değildir. |
| ECC — Extended Country Code | Genişletilmiş ülke kodu. PI ile birlikte ülke/program kimliğine ilişkin ek bilgi verir. |
| RT+ — RadioText Plus | RadioText içeriğinin anlamlı bölümlerini etiketleyen özellik. Uygulama altı ham integer değeri aktarır; etiketleri yorumlamaz. |
| AF — Alternative Frequencies | Aynı programın alternatif yayın frekanslarına geçişi destekleyen RDS özelliği. Aç/kapa ve olay bilgileri var; tam AF listesi ve gerçek otomatik RF geçişi doğrulanmış değildir. |
| CT — Clock Time | RDS saat/tarih bilgisi. Kullanılan Samsung Binder arayüzünde desteklenmiyor. |
| RSSI — Received Signal Strength Indicator | Alınan sinyal gücü göstergesi. Ham cihaz değeri, kalibre edilmiş dBm değildir. |
| SNR — Signal-to-Noise Ratio | Sinyal/gürültü oranı. Ham cihaz değerinin fiziksel dB cinsinden doğruluğu kanıtlanmamıştır. |
| Readback | Bir ayarı yazdıktan sonra donanım/servis üzerinden tekrar okumak. Komut kabulü ile gerçek gözlem arasındaki ayrımı sağlar. |
| Stale / heuristic | Stale, eski gözlem; heuristic, pratik karar kuralıdır. RDS için 15 saniyelik eşik sürekli alım garantisi veya kesin arıza teşhisi değildir. |

Ayrıntılar: [FM kaynak belgesi](../android/fm/README.md), [RDS ve AF durum modeli](architecture.md#rds-ve-af-durum-modeli).

## Ses ve taşıma

### FMP1

**FMP1 — FM Packet Protocol v1**, projeye özel uygulama seviyesindeki ses aktarım protokolüdür. Adı bu dokümantasyonda açıkça belirlenmiştir; mevcut wire tanımlayıcısı `FMP1` değişmez.

Neden gerekli? ADB port yönlendirmesi USB üzerinden TCP byte akışı sağlar; ham PCM'nin blok sınırlarını veya uygulamada düşürülen örnekleri tek başına ifade etmez. FMP1, oturum doğrulamasından sonra her blok için ilk frame numarasını ve uzunluğunu gönderir. İstemci böylece eksik örnekleri raporlayabilir. Protokol bir codec değildir ve örneklere UTC damgası eklemez.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fmp1-packet-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fmp1-packet.svg">
  <img alt="FMP1 başlığı ve ham PCM verisinin yerleşimi" src="assets/fmp1-packet.svg">
</picture>

| Terim | Anlamı ve projedeki karşılığı |
| --- | --- |
| PCM — Pulse Code Modulation | Sesin belirli aralıklarda alınmış sayısal genlik örnekleriyle temsil edilmesi. 44.100 Hz, 16 bit, iki kanal. |
| Sample (örnek) | Tek kanalın bir andaki sayısal genlik değeri. 16 bit PCM'de 2 byte. |
| Sample rate | Saniyedeki örnekleme anı sayısı. Bu projede kanal başına 44.100 örnek/s. |
| Bit depth | Her ses örneğine ayrılan bit sayısı; 16 bit. |
| Mono / stereo / interleaved | Tek kanal / iki kanal / kanal örneklerinin dönüşümlü dizilmesi. FMP1 sırası L, R, L, R şeklindedir. |
| Frame | Tek örnekleme anındaki tüm kanalların örnekleri. İki adet 16 bit örnek = 4 byte/frame. |
| PCM_S16LE | Signed (işaretli) 16-bit little-endian PCM. PCM örnek byte'ları küçük endian; FMP1 başlığı ise big-endian'dır. |
| WAV — Waveform Audio File Format | Ses örnekleri ve format bilgilerini bir dosyada saklayan kapsayıcı. FMP1 akışında WAV başlığı yoktur; host isterse WAV oluşturur. |
| RIFF — Resource Interchange File Format | WAV'ın temel kapsayıcı yapısı. Klasik RIFF'in 32 bit boyut alanları yaklaşık 4 GiB sınırı getirir. |
| Codec | Ses/video kodlayıp çözen yazılım veya donanım. FMP1 kendi başına codec değildir; PCM sıkıştırılmadan gönderilir. |
| TCP — Transmission Control Protocol | Sıralı ve güvenilir byte akışı sağlayan taşıma protokolü. Bağlantı kopabilir ve uygulama daha önce örnek düşürebilir; TCP tek başına kayıpsız ses garantisi değildir. |
| Socket / port | Socket iletişim uç noktasıdır; port bağlantının hedefini belirleyen sayıdır. Java ServerSocket dinler, Python istemcisi bağlanır. |
| Loopback | Bir cihazın kendi ağ adresi (`127.0.0.1`). Telefon TCP sunucusu yalnız kendi loopback adresinde dinler; Pi'nin loopback adresi ayrı bir uçtur. |
| ADB forwarding | `adb forward tcp:0 tcp:DEVICE_PORT`, host'ta dinamik port açar ve telefon portuna yönlendirir. USB ADB ile Wi-Fi gerekmez. TCP bağlantısındaki byte'lar taşınır; FD'ler değil. |
| FD — File Descriptor | Linux'ta açık dosya/soket gibi kaynakları temsil eden süreç içi tamsayı tanıtıcı. Java, PCM'yi AudioRecord'dan okuyup ayrı socket'e yazar; doğrudan FD değiştirme veya FD aktarımı yapılmaz. |
| Zero-copy | Verinin ara kopyaları en aza indiren aktarım yöntemi. Bu implementasyon Java dizileri, kuyruk ve socket kullandığı için zero-copy değildir. |
| Handshake | Akış öncesinde uçların doğru oturumu doğruladığı el sıkışma. İstemci token + LF yollar, sunucu `FMP1 SESSION_ID` + LF döndürür. |
| Token / session ID | Token rastgele 32 küçük hex karakterden oluşan oturum erişim anahtarıdır; session ID oturumun UUID kimliğidir. Token loglanmamalı; bu yöntem TLS şifrelemesi değildir. |
| ASCII / LF | ASCII metin karakter kodlaması; LF (Line Feed) `0x0A` satır sonu byte'ı. FMP1 handshake metinsel, devamı binary'dir. |
| Header / payload | Başlık ve asıl veri. 12 byte başlık: 8 byte signed `first_frame` + 4 byte unsigned `payload_bytes`; PCM yükü 4–8192 byte. |
| Endianness | Çok byte'lı sayının byte sırası. Big-endian en anlamlı byte önce; little-endian en az anlamlı byte önce. |
| Exact-read | İstenen byte sayısı tamamlanana kadar birden fazla socket okuması yapma. TCP read sınırları FMP1 blok sınırlarıyla eşleşmeyebilir. |
| Gap / frame index | Sıra numarasındaki pozitif boşluk, alıcının eksik örnek sayısını gösterir; geriye giden sıra geçersizdir. İlk blok sıfırdan başlamayabilir. |
| Buffer / queue | Üretici ile tüketici hız farkını karşılayan tampon/kuyruk. 32 PCM bloğu tutulabilir, tam bloklarda yaklaşık 1,49 saniye. |
| Drop-oldest | Tampon dolunca en eski bloğu düşürme politikası. Gecikmeyi sınırlar; ses kaybı yaşanabilir. |
| Capture / sink thread | Sesi okuyan iş parçacığı ile ağ soketine yazan ayrı iş parçacığı. Ağ tüketicisinin yavaşlığı capture'ı doğrudan engellemesin diye ayrılmıştır. |
| Native loss | Java kodunun altındaki AudioRecord/driver katmanında oluşabilecek kayıp. FMP1 sıra numaraları bu kaybın yokluğunu kanıtlayamaz. |
| Resampling | Sesin örnekleme hızını değiştirme. STT gerektirirse Pi'de 44,1 kHz stereo sesi uygun mono/16 kHz biçime dönüştürmek ayrı bir işlemdir. |

Ayrıntılar: [FMP1 wire formatı](architecture.md#fmp1-ses-protokolü), [PCM tamponu ve sayaçlar](architecture.md#ses-yakalama-tampon-ve-sağlık), [host kullanım örneği](adb-guide.md#7-usb-pcm-streaming-fmp1).

## Konum ve zaman

| Terim | Anlamı ve projedeki karşılığı |
| --- | --- |
| GPS — Global Positioning System | Uydu tabanlı konum ve zaman sistemi. Android GPS_PROVIDER aracılığıyla konum/zaman gözlemi alınır. |
| GNSS — Global Navigation Satellite System | GPS ve diğer küresel uydu navigasyon sistemlerinin genel adı. Android'deki GPS verileri için kullanılan genel kavram; cihazın bütün uydu sistemlerini desteklediği anlamına gelmez. |
| NMEA — National Marine Electronics Association | Denizcilik/navigasyon iletişim standartlarını geliştiren kuruluş; burada NMEA 0183 tarzı metin cümleleri kastedilir. RMC ve ZDA saat tahmininde değerlendirilir. |
| RMC — Recommended Minimum Specific GNSS Data | Zaman, tarih ve durum gibi alanlar taşıyan NMEA cümlesi. A/V durumu konum geçerliliğini etkiler; uygulama saat tahmini için A veya V'yi belirli koşullarda kabul eder. |
| ZDA — Time & Date | Zaman/tarih taşıyan NMEA cümle türü. |
| GGA / GSA / GSV | Sırasıyla fix bilgisi, kullanılan uydular/çözüm geometrisi, görüşteki uydularla ilgili NMEA cümleleri. Tanılama sayaçları vardır; NMEA'dan konum fallback'i uygulanmaz. |
| Checksum | NMEA cümlesindeki byte'ların XOR tabanlı kontrol özeti. Geçerli checksum, ölçümün fiziksel olarak doğru olduğunu kanıtlamaz. |
| Fix | Alıcının konum çözümü. GPS zaman ve koordinat geçerliliği ayrı değerlendirilir. |
| Provider / accuracy | Android konum gözleminin sağlayıcısı ve tahmini konum doğruluğu (metre). `GPS_PROVIDER` istenir; accuracy bağımsız doğruluk garantisi değildir. |
| Mock location | Yazılımla sağlanan sahte/test konumu. API17 uygulaması bağımsız mock-location tespiti garantisi vermez. |
| UTC — Coordinated Universal Time | Eşgüdümlü evrensel zaman. Uygulamanın çıktısı tahmindir, otoritatif UTC değildir. |
| Wall clock / RTC | Değiştirilebilir takvim saati / Real-Time Clock, donanım saati. GPS tahmini Android wall clock'a dayanmaz; telefon saati otomatik değiştirilmez. |
| Monotonik saat | Takvim saati ayarından bağımsız geçen süre ölçümü. Android `SystemClock.elapsedRealtime()` ile yaş ve süre hesaplanır; mutlak UTC kaynağı değildir. |
| Anchor | Bir UTC gözlemi ve o gözlem anındaki monotonik zamanın eşleşmesi. `estimated_utc = anchor.utc + (now_elapsed - anchor.mono)` ile ilerletilir. |
| Holdover | Yeni gözlem yokken son geçerli anchor'dan zamanı ilerletme. Aynı boot içinde en fazla bir saat; osilatör kayması olabilir. |
| GPS week rollover | GPS hafta sayacı çevriminin tarih sapmasına yol açması. Uygulama 1024 haftalık tek düzeltmeyi sabit tarih penceresiyle sınırlar. |
| Boot UUID | Kernel açılışının benzersiz kimliği. Başka bir boot'tan eski monotonik anchor kullanılmaz. |
| Leap second | UTC'ye eklenen artık saniye. Bu sürümün NMEA ayrıştırıcısı leap second gözlemini kabul etmez. |
| LUT — Look-Up Table | Arama tablosu. GPS konumundan uygun MGM verici/frekans adaylarını seçmek için öngörülen host katmanı; Android APK'larında bulunmaz. |
| MGM — Meteoroloji Genel Müdürlüğü | Projede hedeflenen hava durumu yayını/verici verileriyle ilişkili kurum. |

Zaman kalite etiketleri `GNSS_FIX_TIME` (taze fix zaman gözlemi, 60 s), `NMEA_TIME_UNVERIFIED` (taze NMEA zamanı, 10 s), `HOLDOVER` (1 saat) ve `UNAVAILABLE` (tahmin yok). Bunların hiçbirisi kesin UTC doğruluğu iddiası değildir. [GPS kaynak belgesi](../android/gps/README.md) ve [zaman algoritması](architecture.md#zaman-algoritması).

## Olaylar ve entegrasyon

| Terim | Anlamı ve projedeki karşılığı |
| --- | --- |
| JSON — JavaScript Object Notation | Metinsel, yapılandırılmış veri biçimi. ADB durum/yanıt çıktıları `FMWEATHER_JSON:` ve `FMGPS_JSON:` işaretlerinden sonra okunur. |
| Snapshot | Bir anda alınmış durum görüntüsü. Donanımın son gözlemini taşır; her alanın yeni olduğu varsayılmaz. |
| Journal | Olayları canlı durumdan bağımsız saklayan günlük. FM tarafında SQLite veritabanı ile tutulur. |
| SQLite / transaction | Yerel ilişkisel veritabanı ve birlikte tamamlanan/geri alınan işlem grubu. Olaylar kalıcı saklanır; sınırsız kayıpsızlık garanti edilmez. |
| ACK — Acknowledgment | Onay bildirimi. Komut ACK'si isteğin işlendiğini, olay ACK'si Pi'nin kalıcı kaydı tamamlayıp eski olayların silinmesini istediğini belirtir. TCP yazımının tamamlanması bunların yerine geçmez. |
| UUID — Universally Unique Identifier | 128 bit benzersiz kimlik biçimi. Olaylar ve oturumlar için kullanılır. |
| Request ID / sequence | İstek kimliği ve sıra bilgisi. Eşleşen yanıtı seçmek için kullanılır. Yeniden kullanılmamalıdır. |
| Deduplication / idempotency | Tekrar gelen olayları ayıklama / aynı işlemin tekrarında yan etkinin tekrarlanmaması. FM'in sınırlı bellekteki tekrar kontrolü kalıcı exactly-once garantisi değildir. |
| Polling / timeout | Belirli aralıklarla durum sorgulama / bir işlemin bekleme sınırı. Belirsiz sonuca başarı denmez. |
| Overflow | Kapasite aşımı. FM olay günlüğü dolduğunda eski onaylanmamış olayları koruyup yeni olayı düşürür; PCM tamponu farklı olarak en eski bloğu düşürür. |
| Recovery / retry | Hata sonrası güvenli toparlama / işlem tekrarı. Stop ve cleanup doğrulanmadan kör tekrar yapılmamalı. |
| STT — Speech-to-Text | Sesi metne çevirme. Android köprüleri ham sesi sağlar, STT ayrı işleme katmanıdır. |
| LLM — Large Language Model | Büyük dil modeli. Hedef mimaride bülten metninden yapılandırılmış veri çıkarımı için kullanılabilir; APK içinde çalışmaz. |
| Dashboard | Sistemin sonuçlarını ve durumunu gösteren gösterge paneli. Token gibi hassas erişim verileri buraya taşınmamalıdır. |
| Pipeline | Birbirini izleyen veri işleme aşamaları. Radyo yakalama, ses ön işleme, STT, veri çıkarımı ve sunum hedeflenen zincirdir. |

## Derleme ve dağıtım

| Terim | Anlamı ve projedeki karşılığı |
| --- | --- |
| APK — Android Package | Android'e kurulabilen paket dosyası. İki uygulama ayrı APK olarak dağıtılır. |
| minSdk / targetSdk / compileSdk | Minimum desteklenen Android API seviyesi / hedeflenen davranış seviyesi / derleme için kullanılan API seviyesi. FM/GPS min/target 17; GPS compileSdk 35. |
| SDK / JDK | Software Development Kit / Java Development Kit. Android ve Java derleme araçları. |
| Stub | Derleme için API imzasını temsil eden sınıf. Gerçek donanım işlevini bilgisayarda çalıştırmaz. |
| ECJ — Eclipse Compiler for Java | FM derlemesinde kullanılan Java derleyicisi. |
| Gradle / AGP | Derleme otomasyonu ve Android Gradle Plugin. GPS APK'sı Gradle ile derlenir. |
| AAPT2 / D8 / DEX | Android resource derleme ve bağlama aracı / Java bytecode'u DEX'e dönüştüren araç / Dalvik Executable biçimi. FM Android 4.2 için DEX035 üretir. |
| zipalign / apksigner | APK içindeki veriyi hizalama / APK imzalama ve imzayı doğrulama araçları. |
| Keystore / APK signing | İmzalama anahtarının saklandığı depo ve uygulama paketinin imzalanması. Farklı imza kurulu uygulamanın güncellenmesini engelleyebilir; CI anahtarları şu an kalıcı değil. |
| CI — Continuous Integration | Sürekli entegrasyon. Kaynak değişiklikleri otomatik test ve build aşamalarından geçer. |
| CD — Continuous Delivery | Sürekli teslim. Başarılı APK'nın indirilebilir olarak yayımlanması; telefonlara otomatik kurulum yapılmaz. |
| Workflow / job / runner | GitHub Actions iş akışı / bir görev grubu / görevleri çalıştıran ortam. |
| PR — Pull Request | Değişiklik birleştirme isteği. Bu projede PR'lar test/derleme yapabilir ama release yayımlamaz. |
| Path filter | Değişen dosya yollarına göre iş akışı tetikleme kuralı. Bileşen Markdown dosyaları ve ortak dokümanlar tek başına build başlatmaz. |
| Artifact | Bir CI çalıştırmasının saklanan çıktısı, örneğin APK veya kaynak ZIP. Saklama süresi sınırlıdır. |
| Release / asset / tag | GitHub dağıtım kaydı / kayda yüklenen dosya / Git referansı. `android-latest` aynı iki APK asset'ini günceller; tag her yeni APK ile ilerlemez. |
| Pre-release / immutable | Ön sürüm işareti / değişmez release niteliği. Mevcut release güncellenebilir bir pre-release'dir. |
| SHA-256 — Secure Hash Algorithm, 256 bit | Dosya byte'larından deterministik 256 bit özet üretir. Aynı hash için tekrar upload yapılmaz; APK güvenilirliği veya build tekrar üretilebilirliği tek başına kanıtlanmaz. |
| Reproducible build | Aynı girdilerle byte düzeyinde aynı çıktı üretme hedefi. Zaman damgaları ve değişken imzalama anahtarları sebebiyle henüz garanti edilmez. |
| Regression test | Mevcut işlevlerin sonraki değişikliklerden etkilenmediğini kontrol eden otomatik test. Fiziksel donanım kabul testinin yerine geçmez. |
| SVG — Scalable Vector Graphics | XML tabanlı vektör görsel biçimi. Teknik şemalar yerel açık/koyu SVG çiftleri olarak saklanır. |

Ayrıntılar: [derleme ve yayınlama rehberi](build-and-release.md).
