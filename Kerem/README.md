# FM Weather — Canlı İzleme Dashboard (Kerem)

Disiplinlerarası tasarım projesi için FM yayını üzerinden alınan meteorolojik verilerin ve radyo telemetrisinin, tek ekranda, fare/klavye gerektirmeden gösterimi. HTML, CSS ve modüler JavaScript; harici JS kütüphanesi ya da build adımı yok. Backend: İzzet'in FastAPI/SQLite servisi (değiştirilmedi).

## Kurulum

- `Kerem/assets/turkiye_iller.geojson` gereklidir. Mevcut çalışan kurulumunuzdan koruyun. İlk kurulumda internetli bilgisayarda `python scripts/fetch_map.py` çalıştırın; 81 il adı doğrulanır. Harita verisinin atıf ve lisansı `assets/MAP_SOURCE.md` dosyasındadır. Harita bir kez indirildikten sonra internet gerekmez.
- Backend: `Izzet/` klasöründe `python -m pip install -r requirements.txt`, ardından `python -m uvicorn app.main:app --host 127.0.0.1 --port 5000` (aynı Pi'deki ekran için). Proje için auth etkinleştirilmemelidir. Yerel ağdan erişim gerekiyorsa ekip kararıyla her iki sunucuyu `0.0.0.0` üzerinden çalıştırın; internete açmayın.
- Frontend: `Kerem/` klasöründe `python -m http.server 8080 --bind 127.0.0.1`, Chrome/Chromium'da `http://127.0.0.1:8080/`. Pi'de tam ekran kiosk için örnek: `chromium --kiosk http://127.0.0.1:8080/` (tarayıcı komutu dağıtıma göre değişebilir). Windows'ta test için F11.
- Varsayılan backend adresi, frontend ile aynı hostname ve 5000 portudur. Farklı sunucu kurulacaksa `src/config.js` düzenlenmelidir.

## Canlı ekran

`index.html`: Onaylanan menüsüz, tek ekranlı 16:9 tasarım. Ekran, boyutuna göre orantılı ölçeklenir. Harita, FM/RDS/GPS bilgileri, son bülten ve STT transkripti, SNR/RSSI grafikleri ve sistem sağlığı aynı anda görünür. Kullanıcı eylemi gerekmez; WebSocket ve REST otomatik bağlanır ve bağlantı kesilirse yeniden denenir. Harita İstanbul, İzmir, Trabzon, Ankara, Antalya, Bursa, Samsun, Erzurum, Diyarbakır, Konya ve Gaziantep için mevcut meteorolojik kayıtları sabit gösterir. Ayrı İl Bazlı Hava Durumu paneli 81 ilin tamamını 17 grupta, 6 saniyede bir 5 il (son grupta 1 il) gösterecek şekilde döner. İlk grup İstanbul, İzmir, Trabzon, Ankara, Antalya; diğer iller Türkçe alfabetik sıradadır. Verisi olmayan iller Veri yok / — olarak gösterilir. Tam döngü 102 saniyedir. Harita işaretleri slideshow ile değişmez. REST/WS güncellemeleri zamanlayıcıyı sıfırlamaz; diğer paneller sürekli canlı kalır. Eski/inceleme gerektiren/bağlantısı doğrulanamayan etiketler işaretlenir. SNR/RSSI donanımın ham ölçümleridir; dB/dBm birimi varsayılmaz. Grafik geçersiz ölçüm, frekans değişimi ve zaman boşluklarında kesilir. Son güncelleme alanı son başarılı REST eşitlemesini, harita ve FM alanları kendi veri zamanlarını gösterir. Harita eksikse hata iletisi gösterilir; sahte sınır çizilmez. Uzun bültenler tek ekrana sığması için kısaltılmış görünür. QR kod, menü veya tıklanabilir seçenek yoktur. Şehir döngüsü otomatiktir.

`technical.html`: Geliştirme sırasında kullanılan ayrı teşhis sayfası; normal kiosk ekranından bağlantısı yoktur, sunumda kullanılmaz. Önceki v0.3 geçmiş sorguları ve ayrıntılı API kontrollerini korur. `src/api.js`, `session.js`, `store.js`, `model.js` aynı veri katmanıdır. Kiosk katmanı: `src/kiosk.js`, `src/kiosk-view.js`, `dashboard.css`.

## Testler

Dashboard gercek FM verilerini backend API ve WebSocket uzerinden alir. Simulasyon betigi teslim paketine dahil degildir.

`npm test` (Node 22+). `node tests/integration.mjs http://127.0.0.1:5000` yalnızca boş, geçici bir test veritabanına karşı çalıştırılmalıdır. `tests/browser_test.py` eski teknik ekranın isteğe bağlı Playwright testidir. Kiosk için test kapsamı `tests/kiosk.test.js`, manuel kabul kontrolleri `TEST_REPORT.md` içinde. Gerçek donanım ile uçtan uca test ekibin Pi/telefon cihazları üzerinde yapılmalıdır.

## GitHub teslimi

ZIP, proje kökündeki `Kerem/` klasörüne birleştirilecek dosyaları içerir. Mevcut GeoJSON dosyasını silmeyin. GitHub'ın güncel `main` dalını gerçek bir Git clone ile indirin; ZIP'ten açılan klasör bir Git clone değildir. Bu klasördeki Kerem dosyalarını (yerel GeoJSON dahil; ODbL lisansını ve atıfları koruyarak) clone'un `Kerem/` klasörüne kopyalayın. `git add -- Kerem` ile yalnızca kendi klasörünüzü stage edin; `git diff --cached --stat` ve `git status` ile inceleyin, ardından commit ve push yapın (yetki ve branch koruma kurallarına göre PR gerekebilir). `.venv`, test DB, .env, diğer ekip üyelerinin dosyalarını pushlamayın.
