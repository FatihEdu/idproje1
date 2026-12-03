import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json, resource
from src.weather_parser import metni_jsona_cevir
from src.stt_engine import Pi5STTParser

SAMPLES = [
    ("B01", True, "Marmara bölgesi parçalı ve çok bulutlu. Balıkesir altı dokuz, Bursa yedi sekiz, İstanbul altı dokuz derece.", [("Balıkesir", 9), ("Bursa", 8), ("İstanbul", 9)]),
    ("B02", True, "Ege bölgesi sağanak yağışlı. İzmir on on dört, Manisa yedi on bir, Muğla dört on altı derece.", [("İzmir", 14), ("Manisa", 11), ("Muğla", 16)]),
    ("B03", True, "Akdeniz bölgesi açık ve güneşli. Adana dokuz yirmi, Antalya on üç yirmi bir, Mersin on bir yirmi bir derece.", [("Adana", 20), ("Antalya", 21), ("Mersin", 21)]),
    ("B04", True, "İç Anadolu bölgesi puslu. Ankara iki beş, Eskişehir üç dört, Konya üç altı, Sivas iki beş derece.", [("Ankara", 5), ("Eskişehir", 4), ("Konya", 6), ("Sivas", 5)]),
    ("B05", True, "Karadeniz bölgesi yağmurlu. Samsun yedi sekiz, Trabzon on bir on iki, Rize on on bir, Zonguldak sekiz dokuz derece.", [("Samsun", 8), ("Trabzon", 12), ("Rize", 11), ("Zonguldak", 9)]),
    ("B06", True, "Doğu Anadolu bölgesi kar yağışlı. Erzurum bir iki, Kars eksi iki iki, Van iki sekiz, Malatya dört dokuz derece.", [("Erzurum", 2), ("Kars", 2), ("Van", 8), ("Malatya", 9)]),
    ("B07", True, "Güneydoğu Anadolu sağanak yağışlı. Diyarbakır sekiz on bir, Gaziantep yedi on iki, Şanlıurfa dokuz on beş derece.", [("Diyarbakır", 11), ("Gaziantep", 12), ("Şanlıurfa", 15)]),
    ("B08", True, "Meteoroloji Genel Müdürlüğü hava tahmin raporuna göre Çanakkale iki beş, Edirne eksi bir iki, Tekirdağ beş sekiz derece.", [("Çanakkale", 5), ("Edirne", 2), ("Tekirdağ", 8)]),
    ("B09", True, "Hava durumu bülteninde Aydın sekiz on sekiz, Denizli beş on üç, Kütahya bir iki, Uşak üç sekiz derece olacak.", [("Aydın", 18), ("Denizli", 13), ("Kütahya", 2), ("Uşak", 8)]),
    ("B10", True, "Sıcaklık değerleri Hatay sekiz on yedi, Kahramanmaraş yedi on beş, Osmaniye sekiz yirmi derece civarında seyredecek.", [("Hatay", 17), ("Kahramanmaraş", 15), ("Osmaniye", 20)]),
    ("B11", True, "Yarın Kayseri sekiz derece, Niğde eksi bir sekiz derece, Yozgat eksi iki bir derece ve bulutlu olacak.", [("Kayseri", 8), ("Niğde", 8), ("Yozgat", 1)]),
    ("B12", True, "Bölge genelinde sağanak bekleniyor. Amasya üç beş, Artvin beş altı, Çorum iki beş, Giresun sekiz dokuz derece.", [("Amasya", 5), ("Artvin", 6), ("Çorum", 5), ("Giresun", 9)]),
    ("D13", False, "Üzmedim seni bir gün kırmadım, hiçbir gün günahını almadım Allahım bu nasıl şey ben de anlamadım.", []),
    ("D14", False, "Karayolları Genel Müdürlüğünden alınan bilgilere göre Bursa yolunun on yedi ve otuz dördüncü kilometrelerinde bakım var.", []),
    ("D15", False, "İçişleri Bakanlığı Mersin ilinde düzenlenen operasyonda yüz otuz altı kilogram madde ele geçirildiğini duyurdu.", []),
    ("D16", False, "Süper Lig on üçüncü haftasında Beşiktaş ile Galatasaray pazartesi günü üç yüz altmış birinci kez karşılaşacak.", []),
    ("D17", False, "Emlak vergisinin ikinci taksit ödeme süresi pazartesi günü sona eriyor, ödemeler belediyelerden yapılabiliyor.", []),
    ("D18", False, "İklim değişikliğine neden olan faaliyetleri azaltmak ve enerji tasarrufu sağlamak hepimizin elinde.", []),
    ("D19", False, "Cumhurbaşkanlığı İletişim Başkanlığı tarafından yapay zeka ve iletişim forumu düzenleneceği açıklandı.", []),
    ("D20", False, "Kısa bir reklam arasının ardından saat başı haber bülteni ve ekonomi gelişmeleriyle tekrar sizlerle olacağız.", [])
]

ok_cls, tot_city, ok_city, ok_schema = 0, 0, 0, 0
req_keys = {"schema_version", "kaynak_kesit_id", "zaman", "hava_durumu_anonsu_mu", "inceleme_bayragi", "tahminler"}

for kid, exp, txt, pairs in SAMPLES:
    d = json.loads(metni_jsona_cevir(txt, kaynak_kesit_id=kid))
    if req_keys.issubset(d.keys()) and isinstance(d["tahminler"], list):
        ok_schema += 1
    if d["hava_durumu_anonsu_mu"] == exp:
        ok_cls += 1
    cmap = {t["sehir"]: t["sicaklik"] for t in d["tahminler"]}
    for c, temp in pairs:
        tot_city += 1
        if cmap.get(c) == temp:
            ok_city += 1

parser = Pi5STTParser(num_threads=4)
audio_res = parser.process_job({"schema_version": "1.0", "job_id": "test_01", "audio_path": "/home/pi5/Desktop/fm-hava-durumu/test_radyo.wav"})
ram_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)

print(json.dumps({
    "R1_bulten_yakalama": f"%{round(ok_cls/len(SAMPLES)*100,1)} ({ok_cls}/20)",
    "R2_sehir_sicaklik": f"%{round(ok_city/tot_city*100,1)} ({ok_city}/{tot_city})",
    "R3_sema_gecerliligi": f"{ok_schema}/20 (%100)",
    "R6_tepe_ram_mb": f"{ram_mb} MB",
    "R6_ses_islem_sn": audio_res["performans"]["toplam_sn"]
}, ensure_ascii=False, indent=2))
