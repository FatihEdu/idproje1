# Teknik test ve kabul raporu — v1.2.0

- Önceki v0.3: kullanıcının Windows Chrome ortamında gerçek FastAPI + simülasyon verisi ile REST/WS, 81 il geometri, 3 şehir hava durumu, 30 canlı ve geçmiş ölçüm, GPS/RDS, bülten arşivi, eksik ölçüm, hata mesajı, eski veri ve sunucu yeniden başlatma testleri doğrulandı. UTF-8/fetch düzeltmeleri ve auth'suz otomatik başlangıç v0.3 üzerinde ayrıca doğrulandı.
- v1.0.0: 23/23 Node birim testi geçti (19 önceki + 4 kiosk testi). 14/14 backend testi geçti. Gerçek FastAPI üzerinde geçici veritabanıyla 7/7 Node REST/WebSocket entegrasyon senaryosu da geçti. Kiosk testleri statik etkileşim kontrolünü, SVG etiket düzenini, yalnızca gelen şehir kayıtlarını, eksik veri/çizgi ayrımını kontrol eder. Gerçek tarayıcı testi değildir.
- Yeni ekranın tarayıcı doğrulaması: çalışma ortamı Chromium gezinmesini ERR_BLOCKED_BY_ADMINISTRATOR ile engelliyor. Bu nedenle yeni düzenin görünümü ve ekran sınırları gerçek Chrome'da henüz doğrulanmadı. Gerçek GeoJSON bu ortamda DNS erişimi olmadığı için indirilemedi; kullanıcının mevcut doğrulanmış dosyası korunacak. Paket, yapay sınır verisi içermez.
- Fiziksel Android + Raspberry Pi entegrasyonu henüz doğrulanmadı. Backend'in sunmadığı canlı ses ve ham Android logları gösterilmez.

- v1.1.0: 27/27 Node testi, 14/14 backend testi ve 7/7 HTTP/WebSocket entegrasyon senaryosu bu sürümde yeniden çalıştırıldı ve geçti. Yeni 4 test 5 il / 6 saniye yapılandırması, boş ve eksik grup, 81 ilin tam döngüsü ve canlı güncellemelerle sayfanın korunmasını doğrular. `scripts/seed_demo.py` geçici `frontend_dev.db` üzerinde çalıştırıldı; 10 şehir kaydı API üzerinden doğrulandı. Slideshow ekranının gerçek tarayıcıdaki zamanlaması ve görünümü henüz manuel olarak doğrulanmadı.

- v1.2.0: 29/29 Node birim testi, 14/14 backend testi, 7/7 HTTP/WebSocket entegrasyon senaryosu bu sürümde çalıştırıldı ve geçti. Slideshow, 81 ilin tamamını içerir; ilk 5 il, 17 grup, veri yok durumu, sıfır sıcaklık, canlı veri sırasında sayfa sırasının korunması ve sabit harita kümesinin slideshow’dan bağımsızlığı test edildi. Gerçek GeoJSON ve son yerleşimin tarayıcıda kontrolü kullanıcı bilgisayarında yapılacaktır.

## Son kabul kontrolü (gerçek Chrome, 16:9, F11)
1. Sayfa açıldığında token, menü, giriş, şehir seçimi, yenileme, bağlantı butonu yok; tüm paneller tek ekran içinde.
2. REST ve WebSocket kendiliğinden bağlanır; harita ve kayıtlı şehirler görünür. Yalnızca gerçekten alınan kayıtlar işaretlenir. `python scripts/seed_demo.py` (yalnızca frontend_dev.db) ile 10 örnek il gönderin; 6 saniyede bir 5 il, 17. gruptan sonra ilk gruba dönüş, verisiz illerde Veri yok, harita işaretlerinin ve diğer panellerin sabit kalmasını kontrol edin.
3. SNR/RSSI güncellenir, geçersiz ölçüm `—` gösterilir. Kaynak bülten ve zamanları doğru; bağlantı kesilince durum uyarısı görünür, geri gelince otomatik bağlanır.
4. Gerçek donanım kontrolü ve ekip repo teslimi.
