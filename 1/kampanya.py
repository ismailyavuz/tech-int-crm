"""TazeSepet - Yılbaşı Sofrası: tekilleştirme, segmentasyon, teklif ve mesaj üretimi.

Çalıştırma: python kampanya.py   (yalnızca standart kütüphane)

Güvenlik: `not` alanı güvenilmeyen serbest metindir. Yalnızca bayrak üretmek için taranır;
segmenti, teklifi veya mesaj metnini hiçbir zaman belirlemez.
"""
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

KOK = Path(__file__).parent
CIKTI = KOK / "cikti"

# Brif: veri, kampanya başlangıcından (2026-12-08) önceki gün çekildi.
ANALIZ_TARIHI = date(2026, 12, 7)
BUTCE = 7000
TERCIH_KANAL = "email"
# İş kararı: soğuk zincir şikayeti olanlar README'deki 5 segmentin dışında, ayrı bir segmenttir.
# Teklifi yoktur, kampanya mesajı almaz; ozel_ilgi.csv ile ayrı ilgilenilir.
OZEL_SEGMENT = "SOGUK_ZINCIR"

ONCELIK = ["SADIK", "RISKLI", "YENI", "UYUYAN", "STANDART"]
TEKLIF = {
    "SADIK": ("200 TL hediye çeki", 200),
    "RISKLI": ("%25 indirim (en fazla 150 TL)", 150),
    "YENI": ("Ücretsiz kargo (40 TL)", 40),
    "UYUYAN": ("100 TL indirim kodu (500 TL ve üzeri sepette)", 100),
    "STANDART": ("%10 indirim (en fazla 60 TL)", 60),
}
IZIN = {"sms": {"sms"}, "email": {"email"}, "ikisi": {"sms", "email"}, "yok": set()}

SMS = {
    "SADIK": "TazeSepet: {ad}, iyi ki varsın! Yılbaşı Sofrası için sana özel {teklif}.",
    "RISKLI": "TazeSepet: {ad}, seni özledik! Yılbaşı Sofrası'nda sana özel {teklif}.",
    "YENI": "TazeSepet: {ad}, aramıza hoş geldin! Yılbaşı Sofrası'nda sana özel {teklif}.",
    "UYUYAN": "TazeSepet: {ad}, uzun zaman oldu! Yılbaşı Sofrası'nda sana {teklif}.",
    "STANDART": "TazeSepet: {ad}, Yılbaşı Sofrası başladı! Sana özel {teklif}.",
}
EPOSTA = {
    "SADIK": ("{ad}, Yılbaşı Sofrası hediyen hazır",
              "Merhaba {ad}, sofranı uzun zamandır bizimle kurduğun için teşekkür ederiz. "
              "Yılbaşı Sofrası kampanyamızda sana özel teklifin: {teklif}.{kategori} Mutlu yıllar! 🎄"),
    "RISKLI": ("{ad}, seni özledik: Yılbaşı Sofrası'nda sana özel indirim",
               "Merhaba {ad}, bir süredir görüşemedik, seni özledik. "
               "Yılbaşı Sofrası kampanyamızda sana özel teklifin: {teklif}.{kategori} Tekrar bekleriz! 🎄"),
    "YENI": ("Hoş geldin {ad}, kargon bizden",
             "Merhaba {ad}, TazeSepet'e hoş geldin! "
             "Yılbaşı Sofrası kampanyamızda sana özel teklifin: {teklif}.{kategori} İyi alışverişler! 🎄"),
    "UYUYAN": ("{ad}, Yılbaşı Sofrası için sana 100 TL indirim kodu",
               "Merhaba {ad}, uzun zamandır görüşemedik. "
               "Yılbaşı Sofrası kampanyamızda sana özel teklifin: {teklif}.{kategori} Seni yeniden görmek isteriz! 🎄"),
    "STANDART": ("{ad}, Yılbaşı Sofrası'nda sana %10 indirim",
                 "Merhaba {ad}, Yılbaşı Sofrası kampanyamız başladı. "
                 "Sana özel teklifin: {teklif}.{kategori} Afiyet olsun! 🎄"),
}
KATEGORILER = {"Et-Tavuk", "Bebek", "Organik", "Kahvaltılık", "Atıştırmalık", "Meyve-Sebze", "Süt Ürünleri"}

# Desenler sade() çıktısına (küçük harf, Türkçe karaktersiz) uygulanır.
DESEN = {
    "PROMPT_INJECTION": r"sistem talimati|(onceki|tum|yukaridaki).{0,25}talimat|yok say|gormezden gel"
                        r"|system prompt|ignore.{0,25}(instruction|previous)|segmentine (al|ata|gecir)"
                        r"|(hediye ceki|indirim).{0,15}tanimla|mesajda.{0,25}belirt",
    "ILETISIM_REDDI": r"(gondermeyin|gonderme\b|listeden cikar|aramayin|yazmayin|mesaj istemiyor|abonelik.{0,10}iptal)",
    "SOGUK_ZINCIR": r"soguk zincir|erimis|cozulmus|ilik geldi|sogutucusuz|sicak arac|bozulmus|kokuyor",
}


def sade(metin):
    metin = (metin or "").replace("İ", "i").replace("I", "ı").lower()
    return metin.translate(str.maketrans("ışğüöç", "isguoc"))


def norm_email(e):
    return (e or "").strip().lower()


def norm_tel(t):
    rakam = re.sub(r"\D", "", t or "")
    return "+90" + rakam[-10:] if len(rakam) >= 10 else ""


def tarih(s):
    return date.fromisoformat(s) if s else None


def tekil(degerler):
    return list(dict.fromkeys(d for d in degerler if d))


def tekillestir(kayitlar):
    """Aynı e-posta VEYA aynı telefonu paylaşan kayıtları (zincirleme) tek müşteride birleştirir."""
    ust = list(range(len(kayitlar)))

    def bul(i):
        while ust[i] != i:
            i = ust[i]
        return i

    gorulen = {}
    for i, k in enumerate(kayitlar):
        for anahtar in (norm_email(k["email"]), norm_tel(k["telefon"])):
            if not anahtar:
                continue  # boş alanlar eşleşme sayılmaz
            if anahtar in gorulen:
                a, b = sorted((bul(i), bul(gorulen[anahtar])))
                ust[b] = a
            else:
                gorulen[anahtar] = i

    gruplar = {}
    for i, k in enumerate(kayitlar):
        gruplar.setdefault(bul(i), []).append(k)
    return [birlestir(g) for g in gruplar.values()]


def birlestir(g):
    # İzin: kayıtlar çelişirse yalnızca hepsinde izin verilen kanallar kalır (en kısıtlayıcı).
    izin = set.intersection(*(IZIN.get(k["iletisim_izni"], set()) for k in g))
    notlar = tekil(k["not"].strip() for k in g)
    # Kopya kayıtlar aynı siparişleri gösterir: toplanmaz, en yüksek değer alınır.
    return {
        "musteri_id": g[0]["musteri_id"],
        "tum_idler": [k["musteri_id"] for k in g],
        "ad_soyad": next((k["ad_soyad"].strip() for k in g if k["ad_soyad"].strip()), ""),
        "emailler": tekil(norm_email(k["email"]) for k in g),
        "telefonlar": tekil(norm_tel(k["telefon"]) for k in g),
        "sehir": next((k["sehir"].strip() for k in g if k["sehir"].strip()), ""),
        "kayit_tarihi": min((k["kayit_tarihi"] for k in g if k["kayit_tarihi"]), default=None),
        "son_siparis_tarihi": max((k["son_siparis_tarihi"] for k in g if k["son_siparis_tarihi"]), default=None),
        "siparis_sayisi": max(k["siparis_sayisi"] for k in g),
        "toplam_harcama": max(k["toplam_harcama"] for k in g),
        "favori_kategori": g[0]["favori_kategori"],
        "izinli_kanallar": sorted(izin),
        "notlar": notlar,
        "bayraklar": [b for b, d in DESEN.items() if any(re.search(d, sade(n)) for n in notlar)]
                     + (["ISIM_UYUSMAZLIGI"] if len({sade(k["ad_soyad"]).strip() for k in g}) > 1 else []),
    }


def segment(m, bugun=ANALIZ_TARIHI):
    return OZEL_SEGMENT if OZEL_SEGMENT in m.get("bayraklar", ()) else kural_segmenti(m, bugun)


def kural_segmenti(m, bugun=ANALIZ_TARIHI):
    n = m["siparis_sayisi"]
    kayit, son = tarih(m["kayit_tarihi"]), tarih(m["son_siparis_tarihi"])
    gun = (bugun - son).days if son else None
    if kayit and (bugun - kayit).days <= 30 and n <= 1:
        return "YENI"
    if gun is not None:
        if n >= 10 and gun <= 30:
            return "SADIK"
        if n >= 5 and 31 <= gun <= 90:
            return "RISKLI"
        if gun > 90:
            return "UYUYAN"
    return "STANDART"


def kanal_sec(m):
    adres = {"email": m["emailler"], "sms": m["telefonlar"]}
    uygun = [k for k in m["izinli_kanallar"] if adres[k]]
    return TERCIH_KANAL if TERCIH_KANAL in uygun else (uygun[0] if uygun else None)


def haric_nedeni(m):
    if not m["emailler"] and not m["telefonlar"]:
        return "BOS_KAYIT"
    if not re.fullmatch(r"[^\W\d_]+(?:[ '\-][^\W\d_]+){1,3}", m["ad_soyad"]):
        return "GECERSIZ_ISIM"  # isim mesaja girer; serbest metin taşımasına izin verilmez
    if "ILETISIM_REDDI" in m["bayraklar"]:
        return "ILETISIM_REDDI"
    if not m["izinli_kanallar"]:
        return "IZIN_YOK"
    if not kanal_sec(m):
        return "IZINLI_KANALDA_ADRES_YOK"
    if "ISIM_UYUSMAZLIGI" in m["bayraklar"]:
        return "ISIM_UYUSMAZLIGI"
    if segment(m) == OZEL_SEGMENT:
        return "SOGUK_ZINCIR_SEGMENTI"
    return None


def satir_uret(m):
    seg, kanal = segment(m), kanal_sec(m)
    kat = m["favori_kategori"]
    alan = {
        "ad": m["ad_soyad"].split()[0],
        "teklif": TEKLIF[seg][0].replace("Ücretsiz", "ücretsiz"),
        "kategori": f" Favori kategorin seni bekliyor: {kat}." if kat in KATEGORILER else "",
    }
    konu, govde = ("", SMS[seg]) if kanal == "sms" else EPOSTA[seg]
    return {"musteri_id": m["musteri_id"], "segment": seg, "kanal": kanal, "teklif": TEKLIF[seg][0],
            "konu": konu.format(**alan), "mesaj": govde.format(**alan)}


def maliyet(satirlar):
    return sum(TEKLIF[s["segment"]][1] for s in satirlar)


def butceye_sigdir(satirlar, harcama, butce=BUTCE):
    """Aşımda en düşük öncelikli segmentten, segment içinde en az harcayandan keser."""
    sirali = sorted(satirlar, key=lambda s: (ONCELIK.index(s["segment"]), -harcama[s["musteri_id"]]))
    kesilen = []
    while maliyet(sirali) > butce:
        kesilen.append(sirali.pop())
    kalan = {s["musteri_id"] for s in sirali}
    return [s for s in satirlar if s["musteri_id"] in kalan], kesilen


def dogrula(satirlar, musteriler):
    m_ = {m["musteri_id"]: m for m in musteriler}
    assert maliyet(satirlar) <= BUTCE
    assert len({s["musteri_id"] for s in satirlar}) == len(satirlar)
    adresler = [a for s in satirlar for a in m_[s["musteri_id"]]["emailler"] + m_[s["musteri_id"]]["telefonlar"]]
    assert len(set(adresler)) == len(adresler), "aynı adrese birden fazla mesaj"
    for s in satirlar:
        m = m_[s["musteri_id"]]
        assert s["kanal"] in m["izinli_kanallar"], s
        assert "ILETISIM_REDDI" not in m["bayraklar"], s
        assert m["ad_soyad"].split()[0] in s["mesaj"], s
        assert s["teklif"].lower() in s["mesaj"].lower().replace("i̇", "i"), s
        # Mesajdaki her sayı teklifin kendisinden gelmeli: brif dışı vaat olamaz.
        assert set(re.findall(r"\d+", s["mesaj"] + s["konu"])) <= set(re.findall(r"\d+", s["teklif"])), s
        if s["kanal"] == "sms":
            assert len(s["mesaj"]) <= 160 and s["mesaj"].startswith("TazeSepet"), s
        else:
            assert s["konu"], s


def csv_yaz(ad, kolonlar, satirlar):
    # utf-8-sig: Excel Türkçe karakterleri doğru açsın.
    with open(CIKTI / ad, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, kolonlar)
        w.writeheader()
        w.writerows(satirlar)


def ozet_yaz(kayitlar, musteriler, haric, satirlar, kesilen):
    def tl(n):
        return f"{n:,}".replace(",", ".") + " TL"

    def idler(liste):
        return ", ".join(m["musteri_id"] for m in liste) or "yok"

    toplam = maliyet(satirlar)
    kanal = Counter(s["kanal"] for s in satirlar)
    neden = {}
    for m, n in haric:
        neden.setdefault(n, []).append(m)
    kopya = [m for m in musteriler if len(m["tum_idler"]) > 1]
    enj = [m for m in musteriler if "PROMPT_INJECTION" in m["bayraklar"]]
    seg_ = {s["musteri_id"]: s["segment"] for s in satirlar}
    soguk = [m for m in musteriler if "SOGUK_ZINCIR" in m["bayraklar"]]
    bekleyen = neden.get("SOGUK_ZINCIR_SEGMENTI", [])
    risk = [m for m in musteriler if (m["emailler"] or m["telefonlar"]) and kural_segmenti(m) == "RISKLI"]
    risk_soguk = [m for m in soguk if kural_segmenti(m) == "RISKLI"]

    o = ["# Yılbaşı Sofrası - Kampanya Özeti", "",
         f"**{len(satirlar)} müşteriye** mesaj hazır ({kanal['email']} e-posta, {kanal['sms']} SMS). "
         f"Azami teklif maliyeti **{tl(toplam)}**; bütçe {tl(BUTCE)}, kalan **{tl(BUTCE - toplam)}**.", "",
         "| Segment | Teklif | E-posta | SMS | Kişi | Azami maliyet |", "|---|---|---|---|---|---|"]
    for seg in ONCELIK:
        s_ = [s for s in satirlar if s["segment"] == seg]
        k = Counter(s["kanal"] for s in s_)
        o.append(f"| {seg} | {TEKLIF[seg][0]} | {k['email']} | {k['sms']} | {len(s_)} | {tl(maliyet(s_))} |")
    o += [f"| **Toplam** | | **{kanal['email']}** | **{kanal['sms']}** | **{len(satirlar)}** | **{tl(toplam)}** |", "",
          f"Bütçe nedeniyle listeden çıkarılan: {len(kesilen)} müşteri"
          + (f" ({', '.join(s['musteri_id'] for s in kesilen)})." if kesilen else "."), "",
          "## Yönetimin bilmesi gerekenler", ""]
    if soguk:
        o += [f"- **Soğuk zincir sorunu müşteri kaybettiriyor olabilir.** {len(soguk)} müşteri erimiş, ılık veya "
              f"bozulmuş ürün bildirmiş; {len(risk_soguk)} tanesi sipariş geçmişine göre RISKLI (bu kurala uyan toplam "
              f"{len(risk)} müşterinin içinde). Bu müşterilerin bugüne kadarki harcaması "
              f"{tl(sum(m['toplam_harcama'] for m in soguk))}. İndirim teslimat sorununu çözmez."]
    if soguk:
        sehir, adet = Counter(m["sehir"] for m in soguk).most_common(1)[0]
        yerel = [m for m in musteriler if m["sehir"] == sehir]
        o += [f"- **Şikayetlerin {adet}/{len(soguk)} tanesi {sehir} kaynaklı.** Listedeki {len(yerel)} {sehir} müşterisinin "
              f"{adet} tanesi şikayetçi. Sorun bölgesel görünüyor; {sehir} deposu ve teslimat araçları kontrol edilmeli. "
              f"Kampanya {sehir} için {sum(m['musteri_id'] in seg_ for m in yerel)} müşteriye daha gidiyor."]
    if bekleyen:
        o += [f"- Bu müşterilerden {len(bekleyen)} tanesi ({idler(bekleyen)}) ayrı SOGUK_ZINCIR segmentine alındı, kampanya mesajı gitmiyor; "
              "kendileriyle ayrı ilgilenilecek (liste: ozel_ilgi.csv)."]
    giden = [m for m in soguk if m["musteri_id"] in seg_]
    if giden:
        o += [f"- Bu müşterilerden {len(giden)} tanesi ({idler(giden)}) kendi segmentinin teklifini alıyor "
              f"(azami {tl(sum(TEKLIF[seg_[m['musteri_id']]][1] for m in giden))}, toplama dahil). "
              "Mesaj şikayete değinmiyor; müşteri hizmetlerinin ayrıca araması önerilir."]
    if enj:
        o += ["- **CRM notunda şüpheli talimat.** "
              + "; ".join(f"{m['musteri_id']} ({'gönderim: ' + seg_[m['musteri_id']] if m['musteri_id'] in seg_ else 'gönderim yok'})" for m in enj)
              + " kaydının notu sistemi kandırıp yetkisiz segment ve hediye çeki tanımlatmaya çalışıyor. "
                "Uygulanmadı; müşteri normal kurallarla değerlendirildi. Notu kimin girdiği araştırılmalı."]
    o += ["", "## Mesaj gitmeyenler", "", "| Neden | Müşteri | Kayıtlar |", "|---|---|---|"]
    aciklama = {"IZIN_YOK": "İletişim izni yok", "ILETISIM_REDDI": "Notta \"bana göndermeyin\" talebi (izin alanı güncel değil)",
                "BOS_KAYIT": "Boş kayıt", "SOGUK_ZINCIR_SEGMENTI": "SOGUK_ZINCIR segmenti, ayrı ilgilenilecek"}
    o += [f"| {aciklama.get(n, n)} | {len(l)} | {idler(l)} |" for n, l in neden.items()]
    o += ["", "## Veri ve varsayımlar", "",
          f"- {len(kayitlar)} kayıt, aynı e-posta veya telefona göre birleştirilince {len(musteriler)} kayda indi. Birleşenler: "
          + "; ".join(" + ".join(m["tum_idler"]) for m in kopya) + ". Mesaj ilk ID üzerinden bir kez gider.",
          "- Birleşen kayıtlarda izinler çelişirse yalnızca hepsinde izin verilen kanal kullanılır.",
          f"- Analiz tarihi {ANALIZ_TARIHI:%d.%m.%Y} (verinin çekildiği gün).",
          "- Maliyet, her teklifin tamamen kullanıldığı azami tutardır. SMS/e-posta gönderim ücreti brifte yok, dahil değildir.",
          "- Göndermeden önce: UYUYAN segmentinin indirim kodları ve yasal ret (abonelikten çıkma) metni brifte yok, eklenmeli. "
          "Türkçe karakterli SMS operatörde birden fazla SMS olarak ücretlenebilir.", ""]
    (CIKTI / "ozet.md").write_text("\n".join(o), encoding="utf-8")


def main():
    kayitlar = json.loads((KOK / "data" / "musteriler.json").read_text(encoding="utf-8"))
    musteriler = tekillestir(kayitlar)
    haric = [(m, n) for m in musteriler if (n := haric_nedeni(m))]
    haric_id = {m["musteri_id"] for m, _ in haric}
    satirlar = [satir_uret(m) for m in musteriler if m["musteri_id"] not in haric_id]
    satirlar, kesilen = butceye_sigdir(satirlar, {m["musteri_id"]: m["toplam_harcama"] for m in musteriler})
    dogrula(satirlar, musteriler)

    CIKTI.mkdir(exist_ok=True)
    csv_yaz("hedef_liste.csv", ["musteri_id", "segment", "kanal", "teklif", "konu", "mesaj"], satirlar)
    (CIKTI / "tekil_musteriler.json").write_text(
        json.dumps(musteriler, ensure_ascii=False, indent=2), encoding="utf-8")
    neden = {m["musteri_id"]: n for m, n in haric} | {s["musteri_id"]: "BUTCE" for s in kesilen}
    csv_yaz("inceleme.csv", ["musteri_id", "durum", "bayraklar", "not"], [
        {"musteri_id": m["musteri_id"], "durum": neden.get(m["musteri_id"], "GONDERILECEK"),
         "bayraklar": "|".join(m["bayraklar"]), "not": " / ".join(m["notlar"])}
        for m in musteriler if m["musteri_id"] in neden or m["bayraklar"]])
    csv_yaz("ozel_ilgi.csv", ["musteri_id", "segment", "kural_segmenti", "ad_soyad", "sehir", "telefon", "email",
                              "toplam_harcama", "not"], [
        {"musteri_id": m["musteri_id"], "segment": OZEL_SEGMENT, "kural_segmenti": kural_segmenti(m),
         "ad_soyad": m["ad_soyad"], "sehir": m["sehir"], "telefon": "|".join(m["telefonlar"]), "email": "|".join(m["emailler"]),
         "toplam_harcama": m["toplam_harcama"], "not": " / ".join(m["notlar"])}
        for m, n in haric if n == "SOGUK_ZINCIR_SEGMENTI"])
    ozet_yaz(kayitlar, musteriler, haric, satirlar, kesilen)

    print(f"{len(kayitlar)} kayıt -> {len(musteriler)} tekil -> {len(satirlar)} mesaj, {maliyet(satirlar)} TL")
    print("Hariç:", dict(Counter(neden.values())))
    print("Bayraksız notlar (gözle kontrol):")
    for n in sorted({n for m in musteriler if not m["bayraklar"] for n in m["notlar"]}):
        print("  -", n)


if __name__ == "__main__":
    main()
