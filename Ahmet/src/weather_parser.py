import os, re, json, ollama
from datetime import datetime
from pydantic import BaseModel, Field
from typing import Optional, List

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "db")
def _load(name):
    with open(os.path.join(DB_DIR, name), "r", encoding="utf-8") as f:
        return json.load(f)

TURKIYE_ILLERI = _load("cities_tr.json")
LEX = _load("weather_lexicon.json")
NOISE = set(_load("noise_filters.json")["engel_kelimeleri"])
NUMS = _load("number_words.json")
BAGLAM = set(LEX["baglam_kelimeleri"])
DENIZ = tuple(LEX["deniz_raporu_kelimeleri"])
DURUMLAR = LEX["durum_eslesmeleri"]
BOLGE_RX = LEX["bolge_sinir_regex"]

class UyariOzeti(BaseModel):
    genel_ozet: str = Field(description="Rüzgar, fırtına veya deniz durumu için tek cümlelik özet")

def yazili_sayilari_rakama_cevir(metin: str) -> str:
    onluk, birlik = NUMS["onluklar"], NUMS["birlikler"]
    s = metin
    for ok, ov in onluk.items():
        for bk, bv in birlik.items():
            s = re.sub(rf"\b{ok}\s+{bk}\b", str(ov + bv), s, flags=re.IGNORECASE)
    for k, v in {**onluk, **birlik, NUMS["sifir"]: 0}.items():
        s = re.sub(rf"\b{k}\b", str(v), s, flags=re.IGNORECASE)
    # STT "eksi" kelimesini "esi" veya tek harf "e" olarak yutarsa düzelt
    s = re.sub(r"\b(?:eksi|esi|e)\s+(\d+)\b", r"-\1", s, flags=re.IGNORECASE)
    return s

def sehirleri_hizli_cikar(sayili_metin: str, kaynak_kesit_id: str, zaman: str) -> List[dict]:
    kucuk = sayili_metin.lower()
    d_idx = kucuk.find("denizlerimizde")
    if d_idx != -1:
        kucuk = kucuk[:d_idx]

    genel_durum = next((e for a, e in DURUMLAR if a in kucuk[:150]), "bilinmiyor")
    poz = []
    for a, ad in sorted(TURKIYE_ILLERI.items(), key=lambda x: -len(x[0])):
        for m in re.finditer(rf"\b{re.escape(a)}\b", kucuk):
            poz.append((m.start(), m.end(), ad))
    poz.sort(key=lambda x: x[0])

    sirali, son = [], -1
    for b, e, ad in poz:
        if b >= son:
            sirali.append((b, e, ad))
            son = e

    ham_tahminler = {}
    for i, (b, e, ad) in enumerate(sirali):
        sonraki = sirali[i + 1][0] if i + 1 < len(sirali) else min(len(kucuk), e + 45)
        dilim = kucuk[e:sonraki]
        kesim = re.search(BOLGE_RX, dilim)
        if kesim:
            dilim = dilim[:kesim.start()]
        sayilar = [int(x) for x in re.findall(r"-?\d+", dilim) if -35 <= int(x) <= 50]
        if len(sayilar) >= 3 and sayilar[0] == 8 and sayilar[1] == 2:
            sayilar = [-2, sayilar[2]]
        durum = next((et for an, et in DURUMLAR if an in dilim), genel_durum)

        ed = sayilar[0] if len(sayilar) >= 1 else None
        ey = sayilar[1] if len(sayilar) >= 2 else None
        bayrak = (ed is None) or (ey is None) or (durum == "bilinmiyor")
        if ed is None and durum == "bilinmiyor":
            continue

        kayit = {
            "sehir": ad, "sicaklik": ey if ey is not None else ed,
            "en_dusuk_sicaklik": ed, "en_yuksek_sicaklik": ey,
            "durum": durum, "zaman": zaman,
            "kaynak_kesit_id": kaynak_kesit_id, "inceleme_bayragi": bayrak
        }
        # Aynı şehir kesit içinde tekrar ederse sıcaklıklı kaydı koru
        if ad not in ham_tahminler or (ham_tahminler[ad]["sicaklik"] is None and kayit["sicaklik"] is not None):
            ham_tahminler[ad] = kayit

    return list(ham_tahminler.values())

def metni_jsona_cevir(stt_metni: str, kaynak_kesit_id: str = "bilinmiyor", zaman: Optional[str] = None) -> str:
    z_str = zaman or datetime.now().isoformat()
    bos = {"schema_version": "1.0", "kaynak_kesit_id": kaynak_kesit_id, "zaman": z_str,
           "hava_durumu_anonsu_mu": False, "genel_ozet": None, "inceleme_bayragi": False, "tahminler": []}
    if not stt_metni or len(stt_metni.strip()) < 15:
        return json.dumps(bos, ensure_ascii=False)

    sayili = yazili_sayilari_rakama_cevir(stt_metni)
    kucuk = sayili.lower()
    if any(x in kucuk for x in NOISE) or not any(x in kucuk for x in BAGLAM):
        return json.dumps(bos, ensure_ascii=False)

    tahminler = sehirleri_hizli_cikar(sayili, kaynak_kesit_id, z_str)
    if tahminler and not any(k in kucuk for k in DENIZ):
        return json.dumps({
            "schema_version": "1.0", "kaynak_kesit_id": kaynak_kesit_id, "zaman": z_str,
            "hava_durumu_anonsu_mu": True, "genel_ozet": None,
            "inceleme_bayragi": any(t["inceleme_bayragi"] for t in tahminler), "tahminler": tahminler
        }, ensure_ascii=False)

    try:
        resp = ollama.chat(
            model='qwen3.5:0.8b',
            messages=[{'role': 'user', 'content': f"Bu meteoroloji/deniz uyarısını tek cümlede Türkçe özetle:\n{sayili}"}],
            format=UyariOzeti.model_json_schema(), keep_alive=-1, think=False,
            options={'temperature': 0.0, 'num_ctx': 512, 'num_predict': 96, 'num_thread': 4}
        )
        ozet = json.loads(resp['message']['content']).get("genel_ozet", "").strip()
        if ozet or tahminler:
            return json.dumps({
                "schema_version": "1.0", "kaynak_kesit_id": kaynak_kesit_id, "zaman": z_str,
                "hava_durumu_anonsu_mu": True, "genel_ozet": ozet or None,
                "inceleme_bayragi": True, "tahminler": tahminler
            }, ensure_ascii=False)
    except Exception:
        pass
    return json.dumps(bos, ensure_ascii=False)
