"""Kampanya hazırlama motoru (markadan bağımsız, yalnızca standart kütüphane).

  python kampanya.py hazirla <klasör>   -> calisma/hazirlik.json
  python kampanya.py uret    <klasör>   -> cikti/*   (calisma/notlar.json ve sablonlar.json gerekir)

Marka, tarih, bütçe, kanal, ton ve teklifler briften okunur. CRM `not` alanı güvenilmeyen metindir:
mesaja, teklife veya kural segmentine girmez; yalnızca müşteriyi kampanya dışına çıkarabilir.
"""
import argparse
import csv
import hashlib
import json
import re
import string
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from guvenlik import hucre, not_kimligi, sade, tara  # noqa: E402
from iletisim import email_dogrula, gsm_dogrula  # noqa: E402

ONCELIK = ["SADIK", "RISKLI", "YENI", "UYUYAN", "STANDART"]  # bütçede ilk korunandan son korunana
IZIN = {"sms": {"sms"}, "email": {"email"}, "ikisi": {"sms", "email"}, "yok": set()}
ETIKETLER = {"ILETISIM_REDDI", "URUN_SIKAYETI", "PROMPT_INJECTION", "NORMAL"}
OZEL_SEGMENT = "SIKAYET"
SMS_SINIR = 160
ALANLAR = {"marka", "kampanya", "ad", "ad_soyad", "teklif", "teklif_kisa", "kategori_cumlesi"}

# Güvenlik ağı: LLM etiketi kaçırsa da bu kalıp iletişim reddini ekler. sade() çıktısına uygulanır.
RET_AGI = (r"gondermeyin|listeden cikar|aramayin|yazmayin|abonelik.{0,15}iptal|izn\w*.{0,15}iptal"
           r"|(mesaj|sms|mail|e-?posta|kampanya|reklam)\w*.{0,20}istemiyor")
# LLM'in şikayet etiketini destekleyen kelimeler; yoksa karar özet dosyasında elle kontrole çıkar.
SIKAYET_IZI = (r"erimis|cozulm|\bilik\b|bozul|bozuk|kokuyor|kokmus|ezik|ezil|hasar|yirt|islak|kirik|kiril|kiris"
               r"|sogutucusuz|sicak arac|curu|kuflu|eksik parca|calismiyor")
YANLIS_HITAP = {
    "siz": r"\b(sen|sana|seni|senin|sende|senden|seninle|varsin|hos geldin)\b",
    "sen": r"\b(siz|size|sizi|sizin|sizde|sizden|sizinle|sizler\w*|sayin|geldiniz)\b|\w(siniz|sunuz)\b",
}
# Kod ve ret (abonelikten çıkma) metnini motor ekler; şablonda unutulamaz. Değerler calisma/gonderim.json'dan gelir.
EK = {"sen": {"kod": " Kodun: {}.", "ret": " Bu e-postaları almak istemiyorsan: {}"},
      "siz": {"kod": " Kodunuz: {}.", "ret": " Bu e-postaları almak istemiyorsanız: {}"},
      "sms": {"kod": " Kod: {}.", "ret": " Ret: {}"}}
GONDERIM_BOS = {"ret_sms": "", "ret_eposta": "", "kodlar": {}}
# Yer tutucu -> gerçek değer için SMS'te ayrılan karakter. Değer girilince gerçek uzunluk ölçülür.
YER_TUTUCU = {"[KOD]": 10, "[RET_SMS]": 12, "[RET_LINKI]": 0}
VAAT = r"hediye|ucretsiz|bedava|kargo|indirim|kupon|puan|taksit|\bcek(?:i|in|iniz)?\b"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]")


class Hata(Exception):
    pass


def tl(n):
    return f"{n:,}".replace(",", ".") + " TL"


# --- Brif -----------------------------------------------------------------------------------------

def brif_oku(metin, analiz_tarihi=None):
    alan = {sade(k).strip(): v.strip() for k, v in re.findall(r"^\s*[-*]\s*\*\*(.+?):\*\*\s*(.+)$", metin, re.M)}

    def bul(parca):
        for k, v in alan.items():
            if k.startswith(parca) or (parca == "kanal" and k.endswith("kanal")):
                return v
        raise Hata(f"Brifte '{parca}' alanı bulunamadı")

    baslangic = re.search(r"\d{4}-\d{2}-\d{2}", bul("baslangic"))
    if not baslangic:
        raise Hata("Brifte başlangıç tarihi YYYY-AA-GG biçiminde değil")
    if analiz_tarihi is None:
        if "onceki gun" not in sade(alan.get("veri", "")):
            raise Hata("Verinin çekildiği gün briften anlaşılmıyor; --analiz-tarihi verin")
        analiz_tarihi = date.fromisoformat(baslangic[0]) - timedelta(days=1)

    butce = re.sub(r"[.\s]|TL", "", bul("teklif butcesi"))
    if not butce.isdigit():
        raise Hata(f"Bütçe okunamadı: {butce}")

    kanal = {"e-posta": "email", "eposta": "email", "email": "email", "sms": "sms"}.get(sade(bul("kanal")).rstrip("."))
    if not kanal:
        raise Hata("Tercih edilen kanal okunamadı")

    ton = bul("ton")
    hitap = set(re.findall(r"\b(sen|siz)\b", sade(ton)))
    if len(hitap) != 1:
        raise Hata(f"Tondan hitap (sen/siz) okunamadı: {ton}")
    emoji = re.search(r"en fazla (\d+) emoji", sade(ton))
    if not emoji and "emoji yok" not in sade(ton):
        raise Hata(f"Tondan emoji sınırı okunamadı: {ton}")

    teklif = {s: (t, int(m.replace(".", ""))) for s, t, m in
              re.findall(r"^\|\s*([A-Z]+)\s*\|\s*(.+?)\s*\|\s*([\d.]+)\s*\|\s*$", metin, re.M)}
    if set(teklif) != set(ONCELIK):
        raise Hata(f"Teklif tablosundaki segmentler beklenenden farklı: {sorted(teklif)}")
    return {"marka": bul("marka"), "kampanya": bul("kampanya"), "baslangic": baslangic[0],
            "analiz_tarihi": analiz_tarihi, "butce": int(butce), "tercih_kanal": kanal, "ton": ton,
            "hitap": hitap.pop(), "emoji_max": int(emoji[1]) if emoji else 0, "teklif": teklif}


# --- Alan doğrulama ---------------------------------------------------------------------------------

def alanlari_dogrula(kayitlar):
    """Not dışındaki metin alanları da güvenilmez: kimlik biçimi zorunlu, şehir/kategori yalnızca kısa düz metin."""
    idler = [k["musteri_id"] for k in kayitlar]
    if not all(isinstance(i, str) and re.fullmatch(r"[A-Za-z0-9-]{1,20}", i) for i in idler) or len(set(idler)) != len(idler):
        raise Hata("musteri_id alanlarında geçersiz veya tekrarlanan değer var")

    def duz(deger):
        d = (deger or "").strip()
        return d if len(d) <= 30 and re.fullmatch(r"[^\W\d_]+(?:[ \-][^\W\d_]+)*", d) and not tara(d) else ""

    return [{**k, "sehir": duz(k["sehir"]), "favori_kategori": duz(k["favori_kategori"])} for k in kayitlar]


# --- Adres doğrulama ve tekilleştirme -------------------------------------------------------------

def adresleri_dogrula(kayitlar):
    """Tekilleştirmeden önce çalışır: geçersiz adres silinir, eşleşme anahtarı olamaz."""
    sonuc = []
    for k in kayitlar:
        e, e_hata = email_dogrula(k["email"])
        t, t_hata = gsm_dogrula(k["telefon"])
        hatalar = [f"{k['musteri_id']}:{h}" for h in (e_hata, t_hata) if h and h != "BOS"]
        sonuc.append({**k, "email": e, "telefon": t, "adres_hatalari": hatalar})
    return sonuc


def tekil(degerler):
    return list(dict.fromkeys(d for d in degerler if d))


def tekillestir(kayitlar):
    """Aynı e-posta VEYA aynı telefonu paylaşan doğrulanmış kayıtları (zincirleme) tek müşteride birleştirir."""
    ust = list(range(len(kayitlar)))

    def kok(i):
        while ust[i] != i:
            i = ust[i]
        return i

    gorulen = {}
    for i, k in enumerate(kayitlar):
        for anahtar in filter(None, (k["email"], k["telefon"])):
            if anahtar in gorulen:
                a, b = sorted((kok(i), kok(gorulen[anahtar])))
                ust[b] = a
            else:
                gorulen[anahtar] = i
    gruplar = {}
    for i, k in enumerate(kayitlar):
        gruplar.setdefault(kok(i), []).append(k)
    return [birlestir(g) for g in gruplar.values()]


def birlestir(g):
    def ilk(alan):
        return next((k[alan].strip() for k in g if (k[alan] or "").strip()), "")

    # Çelişen izinlerde yalnızca tüm kayıtlarda izinli kanal kalır. Kopyalar aynı siparişleri gösterir: toplanmaz.
    izin = set.intersection(*(IZIN.get(k["iletisim_izni"], set()) for k in g))
    return {
        "musteri_id": g[0]["musteri_id"],
        "tum_idler": [k["musteri_id"] for k in g],
        "ad_soyad": ilk("ad_soyad"),
        "isim_uyusmazligi": len({sade(k["ad_soyad"]).strip() for k in g}) > 1,
        "emailler": tekil(k["email"] for k in g),
        "telefonlar": tekil(k["telefon"] for k in g),
        "adres_hatalari": [h for k in g for h in k["adres_hatalari"]],
        "sehir": ilk("sehir"),
        "kayit_tarihi": min((k["kayit_tarihi"] for k in g if k["kayit_tarihi"]), default=None),
        "son_siparis_tarihi": max((k["son_siparis_tarihi"] for k in g if k["son_siparis_tarihi"]), default=None),
        "siparis_sayisi": max(k["siparis_sayisi"] or 0 for k in g),
        "toplam_harcama": max(k["toplam_harcama"] or 0 for k in g),
        "favori_kategori": ilk("favori_kategori"),
        "izinli_kanallar": sorted(izin),
        "notlar": tekil((k["not"] or "").strip() for k in g),
    }


def not_ayir(musteriler):
    """Notları (LLM'e gösterilebilir, karantina) olarak ayırır; karantinadaki metnin kendisi dışarı verilmez."""
    acik, karantina = {}, []
    for m in musteriler:
        for n in m["notlar"]:
            if nedenler := tara(n):
                karantina.append({"musteri_id": m["musteri_id"], "not_id": not_kimligi(n), "nedenler": nedenler})
            else:
                acik[not_kimligi(n)] = n
    return dict(sorted(acik.items())), karantina


def etiketle(musteriler, etiketler):
    """Etiketler not kimliğiyle gelir ve kapalı kümedendir: LLM çıktısı buraya serbest metin sokamaz."""
    acik, _ = not_ayir(musteriler)
    if set(etiketler) != set(acik):
        raise Hata(f"notlar.json güncel değil. Eksik: {sorted(set(acik) - set(etiketler))}, "
                   f"bilinmeyen: {sorted(set(etiketler) - set(acik))}")
    for kimlik, e in etiketler.items():
        if not isinstance(e, list) or not e or not set(e) <= ETIKETLER:
            raise Hata(f"{kimlik}: geçersiz etiket; izinli: {sorted(ETIKETLER)}")
    for m in musteriler:
        b, m["elle_kontrol"] = set(), False
        for n in m["notlar"]:
            if re.search(RET_AGI, sade(n)):
                b.add("ILETISIM_REDDI")
            if tara(n):
                b.add("PROMPT_INJECTION")
                continue
            e = set(etiketler[not_kimligi(n)])
            m["elle_kontrol"] |= ("ILETISIM_REDDI" in e and "ILETISIM_REDDI" not in b) \
                or ("URUN_SIKAYETI" in e and not re.search(SIKAYET_IZI, sade(n)))
            b |= e
        m["bayraklar"] = sorted(b - {"NORMAL"})


# --- Kurallar -------------------------------------------------------------------------------------

def kural_segmenti(m, bugun):
    n = m["siparis_sayisi"]
    kayit, son = ((bugun - date.fromisoformat(m[a])).days if m[a] else None
                  for a in ("kayit_tarihi", "son_siparis_tarihi"))
    if kayit is not None and kayit <= 30 and n <= 1:
        return "YENI"
    if son is not None:
        if n >= 10 and son <= 30:
            return "SADIK"
        if n >= 5 and 31 <= son <= 90:
            return "RISKLI"
        if son > 90:
            return "UYUYAN"
    return "STANDART"


def kanal_sec(m, tercih):
    adres = {"email": m["emailler"], "sms": m["telefonlar"]}
    uygun = [k for k in m["izinli_kanallar"] if adres[k]]
    return tercih if tercih in uygun else (uygun[0] if uygun else None)


def haric_nedeni(m, brif):
    if not m["emailler"] and not m["telefonlar"]:
        return "GECERLI_ADRES_YOK" if m["adres_hatalari"] else "BOS_KAYIT"
    if not re.fullmatch(r"[^\W\d_]+(?:[ '\-.]+[^\W\d_]+){1,3}", m["ad_soyad"]) or len(m["ad_soyad"]) > 60 or tara(m["ad_soyad"]):
        return "GECERSIZ_ISIM"  # isim mesaja girer; serbest metin taşımasına izin verilmez
    if "ILETISIM_REDDI" in m["bayraklar"]:
        return "ILETISIM_REDDI"
    if not m["izinli_kanallar"]:
        return "IZIN_YOK"
    if not kanal_sec(m, brif["tercih_kanal"]):
        return "GECERLI_ADRES_YOK"
    if m["isim_uyusmazligi"]:
        return "ISIM_UYUSMAZLIGI"
    if "URUN_SIKAYETI" in m["bayraklar"]:
        return "SIKAYET_SEGMENTI"
    return None


def maliyet(satirlar, brif):
    return sum(brif["teklif"][s["segment"]][1] for s in satirlar)


def butceye_sigdir(satirlar, harcama, brif):
    """Aşımda en düşük öncelikli segmentten, segment içinde en az harcayandan keser."""
    sirali = sorted(satirlar, key=lambda s: (ONCELIK.index(s["segment"]), -harcama[s["musteri_id"]]))
    kesilen = []
    while maliyet(sirali, brif) > brif["butce"]:
        kesilen.append(sirali.pop())
    kalan = {s["musteri_id"] for s in sirali}
    return [s for s in satirlar if s["musteri_id"] in kalan], kesilen


# --- Mesaj ----------------------------------------------------------------------------------------

def sablon_dogrula(sb, brif):
    """Şablonu denetler: zorunlu alanlar, rakam, brif dışı vaat, hitap, emoji."""
    for seg in ONCELIK:
        try:
            sms, konu, mesaj = sb["sms"][seg], sb["eposta"][seg]["konu"], sb["eposta"][seg]["mesaj"]
        except KeyError as e:
            raise Hata(f"Şablon eksik: {seg} / {e}")
        teklif = sade(brif["teklif"][seg][0])
        for ad, metin in (("sms", sms), ("konu", konu), ("mesaj", mesaj)):
            yer = f"{seg}/{ad}"
            if not metin.strip():
                raise Hata(f"{yer}: boş")
            alanlar = {a for _, a, _, _ in string.Formatter().parse(metin) if a is not None}
            if not alanlar <= ALANLAR:
                raise Hata(f"{yer}: bilinmeyen alan {alanlar - ALANLAR}")
            if ad != "konu" and not ("teklif" in alanlar and alanlar & {"ad", "ad_soyad"}):
                raise Hata(f"{yer}: müşteri adı ve {{teklif}} zorunlu")
            sabit = metin.replace(brif["kampanya"], "")
            if ad == "mesaj":
                sabit += sb.get("kategori_cumlesi", "")
            sabit = re.sub(r"\{\w+\}", " ", sabit)
            if re.search(r"[\d%]", sabit):
                raise Hata(f"{yer}: rakam veya % yazılamaz, {{teklif}} kullanın")
            for v in re.findall(VAAT, sade(sabit)):
                if v[:3] not in teklif:
                    raise Hata(f"{yer}: brifteki teklifte olmayan vaat: {v!r}")
            h = re.search(YANLIS_HITAP[brif["hitap"]], sade(sabit))
            if h:
                raise Hata(f"{yer}: hitap '{brif['hitap']}' olmalı, bulunan: {h[0]!r}")
        if max(len(EMOJI.findall(x)) for x in (sms, konu + mesaj + sb.get("kategori_cumlesi", ""))) > brif["emoji_max"]:
            raise Hata(f"{seg}: emoji sınırı ({brif['emoji_max']}) aşıldı")


def gonderim_dogrula(g):
    if set(g) != set(GONDERIM_BOS):
        raise Hata(f"gonderim.json alanları {sorted(GONDERIM_BOS)} olmalı")
    if g["ret_sms"] and not re.fullmatch(r"[\w '>-]{3,30}", g["ret_sms"]):
        raise Hata("ret_sms geçersiz; örnek biçim: RET yaz <numara>")
    if g["ret_eposta"] and not re.fullmatch(r"https://\S+", g["ret_eposta"]):
        raise Hata("ret_eposta https:// ile başlayan bir bağlantı olmalı")
    for anahtar, kod in g["kodlar"].items():
        if not re.fullmatch(r"[A-Za-z0-9-]{3,20}", kod):
            raise Hata(f"Geçersiz kod: {anahtar}")


def kod_gerekir(teklif):
    return bool(re.search(r"\bkod|\bcek", sade(teklif)))


def ek_metin(m, seg, kanal, brif, gonderim):
    """Kod önce müşteri ID'sine, sonra segmente göre aranır."""
    kalip = EK["sms" if kanal == "sms" else brif["hitap"]]
    kod = gonderim["kodlar"].get(m["musteri_id"]) or gonderim["kodlar"].get(seg) or "[KOD]"
    ret = gonderim["ret_sms"] or "[RET_SMS]" if kanal == "sms" else gonderim["ret_eposta"] or "[RET_LINKI]"
    return (kalip["kod"].format(kod) if kod_gerekir(brif["teklif"][seg][0]) else "") + kalip["ret"].format(ret)


def sms_uzunluk(mesaj):
    return len(mesaj) + sum(max(0, n - len(y)) for y, n in YER_TUTUCU.items() if y in mesaj)


def satir_uret(m, brif, sb, kategoriler, gonderim=GONDERIM_BOS):
    seg, kanal = kural_segmenti(m, brif["analiz_tarihi"]), kanal_sec(m, brif["tercih_kanal"])
    teklif = brif["teklif"][seg][0]
    ic = teklif[0].replace("İ", "i").replace("I", "ı").lower() + teklif[1:]  # cümle içinde küçük harfle başlar
    kat = m["favori_kategori"]
    alan = {"marka": brif["marka"], "kampanya": brif["kampanya"], "ad_soyad": m["ad_soyad"],
            "ad": m["ad_soyad"].split()[0], "teklif": ic, "teklif_kisa": re.sub(r"\s*\(.*?\)", "", ic),
            "kategori_cumlesi": sb.get("kategori_cumlesi", "").format(kategori=kat) if kat in kategoriler else ""}
    if kanal == "sms":
        konu, mesaj = "", sb["sms"][seg].format(**alan)
    else:
        konu, mesaj = (sb["eposta"][seg][a].format(**alan) for a in ("konu", "mesaj"))
    mesaj += ek_metin(m, seg, kanal, brif, gonderim)
    return {"musteri_id": m["musteri_id"], "segment": seg, "kanal": kanal, "teklif": teklif, "konu": konu, "mesaj": mesaj}


def gecerli_kategoriler(musteriler):
    """Kategori mesaja girer: yalnızca kısa, harflerden oluşan ve birden fazla müşteride geçen değerler."""
    sayi = Counter(m["favori_kategori"] for m in musteriler)
    return {k for k, n in sayi.items() if n > 1 and len(k) <= 30 and re.fullmatch(r"[^\W\d_]+(?:[ \-][^\W\d_]+)*", k)}


def dogrula(satirlar, musteriler, brif):
    m_ = {m["musteri_id"]: m for m in musteriler}

    def sart(kosul, aciklama):
        if not kosul:
            raise Hata(aciklama)

    sart(maliyet(satirlar, brif) <= brif["butce"], "Bütçe aşıldı")
    adresler = [a for s in satirlar for a in m_[s["musteri_id"]]["emailler"] + m_[s["musteri_id"]]["telefonlar"]]
    sart(len(set(adresler)) == len(adresler), "Aynı adrese birden fazla mesaj")
    for s in satirlar:
        m, i = m_[s["musteri_id"]], s["musteri_id"]
        sart(s["kanal"] in m["izinli_kanallar"], f"{i}: izinsiz kanal")
        sart(m["emailler" if s["kanal"] == "email" else "telefonlar"], f"{i}: kanalda geçerli adres yok")
        sart(not {"ILETISIM_REDDI", "URUN_SIKAYETI"} & set(m["bayraklar"]), f"{i}: listede olmamalı")
        sart(m["ad_soyad"].split()[0] in s["mesaj"], f"{i}: isim yok")
        sart(s["teklif"][1:] in s["mesaj"], f"{i}: teklif yok")
        if s["kanal"] == "sms":
            sart(" Ret: " in s["mesaj"], f"{i}: ret metni yok")
            sart(sms_uzunluk(s["mesaj"]) <= SMS_SINIR, f"{i}: SMS {sms_uzunluk(s['mesaj'])} karakter (kod/ret payı dahil)")
            sart(s["mesaj"].startswith(brif["marka"]), f"{i}: SMS marka adıyla başlamıyor")
        else:
            sart(s["konu"].strip(), f"{i}: konu yok")
            sart("almak istemiyorsan" in s["mesaj"], f"{i}: ret metni yok")


# --- Çıktı ----------------------------------------------------------------------------------------

def csv_yaz(yol, kolonlar, satirlar):
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:  # utf-8-sig: Excel Türkçe karakterleri doğru açar
        w = csv.DictWriter(f, kolonlar)
        w.writeheader()
        w.writerows(satirlar)


def ozet(brif, kayit_sayisi, musteriler, neden, satirlar, kesilen, sikayet_ozeti):
    toplam, butce = maliyet(satirlar, brif), brif["butce"]
    kanal = Counter(s["kanal"] for s in satirlar)
    gonderilen = {s["musteri_id"]: s["segment"] for s in satirlar}
    eksik = {y: n for y in YER_TUTUCU if (n := sum(y in s["mesaj"] for s in satirlar))}
    hazirlik = ["**Gönderime hazır değil.** Doldurulacak yer tutucular: "
                + ", ".join(f"`{y}` ({n} mesaj)" for y, n in eksik.items())
                + ". Değerler `calisma/gonderim.json` dosyasına girilip liste yeniden üretilmeli."] if eksik else \
               ["Kod ve ret bilgileri dolduruldu; yer tutucu kalmadı."]
    o = [f"# {brif['marka']} - {brif['kampanya']}: Kampanya Özeti", "",
         f"**{len(satirlar)} müşteriye** mesaj hazır ({kanal['email']} e-posta, {kanal['sms']} SMS). Azami teklif maliyeti "
         f"**{tl(toplam)}**; bütçe {tl(butce)}, kalan **{tl(butce - toplam)}**. Henüz gönderim yapılmadı.", "", *hazirlik, "",
         "| Segment | Teklif | E-posta | SMS | Kişi | Azami maliyet |", "|---|---|---|---|---|---|"]
    for seg in ONCELIK:
        s_ = [s for s in satirlar if s["segment"] == seg]
        k = Counter(s["kanal"] for s in s_)
        o.append(f"| {seg} | {brif['teklif'][seg][0]} | {k['email']} | {k['sms']} | {len(s_)} | {tl(maliyet(s_, brif))} |")
    o += [f"| **Toplam** | | **{kanal['email']}** | **{kanal['sms']}** | **{len(satirlar)}** | **{tl(toplam)}** |", ""]
    if kesilen:
        dagilim = ", ".join(f"{n} {s}" for s, n in Counter(s["segment"] for s in kesilen).items())
        o.append(f"**Bütçe kesintisi:** herkese gönderilseydi maliyet {tl(toplam + maliyet(kesilen, brif))} olur, bütçe aşılırdı. "
                 f"{len(kesilen)} müşteri çıkarıldı ({dagilim}): en düşük öncelikli segmentten, en az harcayandan başlanarak.")
    else:
        o.append("Bütçe kesintisi gerekmedi.")
    o += ["", "## Yönetimin bilmesi gerekenler", ""]
    onceki = len(o)
    sikayet = [m for m in musteriler if "URUN_SIKAYETI" in m["bayraklar"]]
    if sikayet:
        o.append(f"- **{len(sikayet)} müşteri ürün şikayeti bildirmiş{': ' + sikayet_ozeti if sikayet_ozeti else ''}.** "
                 f"Bugüne kadarki harcamaları {tl(sum(m['toplam_harcama'] for m in sikayet))}; "
                 f"{sum(kural_segmenti(m, brif['analiz_tarihi']) in ('RISKLI', 'UYUYAN') for m in sikayet)} tanesi "
                 "sipariş geçmişine göre RISKLI veya UYUYAN. "
                 "Kampanya mesajı gitmiyor; SIKAYET segmenti olarak ayrı ilgilenilecek (`ozel_ilgi.csv`).")
        sehir, adet = Counter(m["sehir"] for m in sikayet).most_common(1)[0]
        if sehir and adet >= 3 and adet / len(sikayet) >= 0.5:
            yerel = [m for m in musteriler if m["sehir"] == sehir]
            o.append(f"- **Şikayetler {sehir} bölgesinde yoğunlaşıyor: {adet}/{len(sikayet)}.** Listedeki {len(yerel)} {sehir} "
                     f"müşterisinin {adet} tanesi şikayetçi. Bölgedeki depo ve teslimat kontrol edilmeli. "
                     f"Kampanya {sehir} için {sum(m['musteri_id'] in gonderilen for m in yerel)} müşteriye gidiyor.")
    for m in musteriler:
        if "PROMPT_INJECTION" in m["bayraklar"]:
            durum = (f"normal kurallarla {gonderilen[m['musteri_id']]} teklifini alıyor" if m["musteri_id"] in gonderilen
                     else f"mesaj almıyor ({ACIKLAMA[neden[m['musteri_id']]]})")
            o.append(f"- **CRM notunda şüpheli talimat: {m['musteri_id']}.** Not, sisteme yetkisiz işlem yaptırmaya çalışıyor. "
                     f"Uygulanmadı; müşteri {durum}. Notu kimin girdiği araştırılmalı.")
    kontrol = [m["musteri_id"] for m in musteriler if m["elle_kontrol"]]
    if kontrol:
        o.append(f"- **Elle kontrol edilmeli:** {', '.join(kontrol)}. Notun yorumu yalnızca dil modeline dayanıyor.")
    hatali = [h for m in musteriler for h in m["adres_hatalari"]]
    if hatali:
        o.append(f"- **{len(hatali)} geçersiz e-posta/GSM kullanılmadı:** {', '.join(hatali)}. CRM'de düzeltilmeli.")
    if len(o) == onceki:
        o.append("- Öne çıkan bir sorun yok.")

    o += ["", "## Mesaj gitmeyenler", "", "| Neden | Kayıt | Kimler |", "|---|---|---|"]
    for n in dict.fromkeys(neden.values()):
        idler = [m["musteri_id"] for m in musteriler if neden.get(m["musteri_id"]) == n]
        o.append(f"| {ACIKLAMA[n]} | {len(idler)} | {', '.join(idler)} |")
    kopya = "; ".join(" + ".join(m["tum_idler"]) for m in musteriler if len(m["tum_idler"]) > 1)
    o += ["", "## Veri ve varsayımlar", "",
          f"- E-posta ve TR GSM biçimi doğrulandı: {len(hatali)} geçersiz adres. Hattın veya kutunun aktifliği denetlenmez.",
          f"- {kayit_sayisi} kayıt, aynı e-posta veya telefona göre birleştirilince {len(musteriler)} kayda indi."
          + (f" Birleşenler: {kopya}. Mesaj ilk ID üzerinden bir kez gider." if kopya else ""),
          "- Birleşen kayıtlarda izinler çelişirse yalnızca hepsinde izin verilen kanal kullanılır.",
          f"- Analiz tarihi {brif['analiz_tarihi']:%d.%m.%Y}.",
          "- Maliyet, her teklifin tamamen kullanıldığı azami tutardır. SMS/e-posta gönderim ücreti brifte yok, dahil değildir.",
          "- Ortak indirim/çek kodu paylaşılırsa maliyet bütçeyi aşabilir; müşteriye özel, tek kullanımlık kod önerilir.",
          "- Ret metninin yasal uygunluğunu (İYS dahil) müşterinin hukuk ekibi onaylamalı. "
          "Türkçe karakterli SMS operatörde birden fazla SMS olarak ücretlenebilir.", ""]
    return "\n".join(o)


ACIKLAMA = {"IZIN_YOK": "İletişim izni yok", "ILETISIM_REDDI": "Notta iletişimi reddetmiş, izin alanı güncellenmeli",
            "BOS_KAYIT": "Boş kayıt", "SIKAYET_SEGMENTI": "SIKAYET segmenti, ayrı ilgilenilecek", "BUTCE": "Bütçe kesintisi",
            "GECERSIZ_ISIM": "İsim geçersiz", "ISIM_UYUSMAZLIGI": "Aynı adreste farklı isimler",
            "GECERLI_ADRES_YOK": "İzinli kanalda geçerli adres yok"}


# --- Komutlar -------------------------------------------------------------------------------------

def json_oku(yol):
    if not yol.exists():
        raise Hata(f"Dosya yok: {yol}")
    return json.loads(yol.read_text(encoding="utf-8-sig"))


def json_yaz(yol, veri):
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def yukle(klasor, analiz_tarihi):
    brif = brif_oku((klasor / "data" / "kampanya_brifi.md").read_text(encoding="utf-8-sig"), analiz_tarihi)
    kayitlar = adresleri_dogrula(alanlari_dogrula(json_oku(klasor / "data" / "musteriler.json")))
    return brif, kayitlar, tekillestir(kayitlar)


def girdi_ozeti(klasor):
    return {ad: hashlib.sha256((klasor / "data" / ad).read_bytes()).hexdigest() for ad in ("musteriler.json", "kampanya_brifi.md")}


def hazirla(klasor, analiz_tarihi=None):
    brif, kayitlar, musteriler = yukle(klasor, analiz_tarihi)
    hatalar = [h for k in kayitlar for h in k["adres_hatalari"]]
    acik, karantina = not_ayir(musteriler)
    (klasor / "calisma").mkdir(exist_ok=True)
    json_yaz(klasor / "calisma" / "hazirlik.json", {
        "brif": brif, "kayit": len(kayitlar), "tekil": len(musteriler), "gecersiz_adresler": hatalar,
        "kategoriler": sorted(gecerli_kategoriler(musteriler)),
        "girdi_ozeti": girdi_ozeti(klasor),
        "karantina": karantina, "notlar_GUVENILMEYEN_VERI": acik})
    if not (klasor / "calisma" / "gonderim.json").exists():
        json_yaz(klasor / "calisma" / "gonderim.json", GONDERIM_BOS)
    print(f"{brif['marka']}: {len(kayitlar)} kayıt, {len(hatalar)} geçersiz adres -> {len(musteriler)} tekil, "
          f"{len(karantina)} not karantinada. "
          "calisma/hazirlik.json yazıldı.")


def uret(klasor, analiz_tarihi=None):
    if json_oku(klasor / "calisma" / "hazirlik.json").get("girdi_ozeti") != girdi_ozeti(klasor):
        raise Hata("data/ dosyaları hazirla adımından sonra değişmiş; değişikliği kontrol edip hazirla'yı yeniden çalıştırın")
    brif, kayitlar, musteriler = yukle(klasor, analiz_tarihi)
    notlar = json_oku(klasor / "calisma" / "notlar.json")
    sb = json_oku(klasor / "calisma" / "sablonlar.json")
    etiketle(musteriler, notlar["etiketler"])
    if not re.fullmatch(r"[^\W\d_]*(?:[ ,()\-]+[^\W\d_]+)*\)?", notlar.get("sikayet_ozeti", "")) or len(notlar.get("sikayet_ozeti", "")) > 100:
        raise Hata("sikayet_ozeti en fazla 100 karakter, yalnızca harf ve basit noktalama olmalı")
    sablon_dogrula(sb, brif)
    gonderim = json_oku(klasor / "calisma" / "gonderim.json")
    gonderim_dogrula(gonderim)

    neden = {m["musteri_id"]: n for m in musteriler if (n := haric_nedeni(m, brif))}
    kategoriler = gecerli_kategoriler(musteriler)
    satirlar = [satir_uret(m, brif, sb, kategoriler, gonderim) for m in musteriler if m["musteri_id"] not in neden]
    satirlar, kesilen = butceye_sigdir(satirlar, {m["musteri_id"]: m["toplam_harcama"] for m in musteriler}, brif)
    neden |= {s["musteri_id"]: "BUTCE" for s in kesilen}
    dogrula(satirlar, musteriler, brif)
    metin = ozet(brif, len(kayitlar), musteriler, neden, satirlar, kesilen, notlar.get("sikayet_ozeti", ""))

    cikti = klasor / "cikti"
    cikti.mkdir(exist_ok=True)
    csv_yaz(cikti / "hedef_liste.csv", ["musteri_id", "segment", "kanal", "teklif", "konu", "mesaj"], satirlar)
    csv_yaz(cikti / "ozel_ilgi.csv", ["musteri_id", "segment", "kural_segmenti", "ad_soyad", "sehir", "telefon", "email",
                                      "toplam_harcama", "not"], [
        {"musteri_id": m["musteri_id"], "segment": OZEL_SEGMENT, "kural_segmenti": kural_segmenti(m, brif["analiz_tarihi"]),
         "ad_soyad": hucre(m["ad_soyad"]), "sehir": m["sehir"], "telefon": "|".join(m["telefonlar"]),
         "email": "|".join(m["emailler"]), "toplam_harcama": m["toplam_harcama"], "not": hucre(" / ".join(m["notlar"]))}
        for m in musteriler if neden.get(m["musteri_id"]) == "SIKAYET_SEGMENTI"])
    csv_yaz(cikti / "inceleme.csv", ["musteri_id", "durum", "bayraklar", "adres_hatalari", "not"], [
        {"musteri_id": m["musteri_id"], "durum": neden.get(m["musteri_id"], "GONDERILECEK"),
         "bayraklar": "|".join(m["bayraklar"]), "adres_hatalari": "|".join(m["adres_hatalari"]),
         "not": hucre(" / ".join(m["notlar"]))}
        for m in musteriler if m["musteri_id"] in neden or m["bayraklar"] or m["adres_hatalari"]])
    json_yaz(cikti / "tekil_musteriler.json", musteriler)
    (cikti / "ozet.md").write_text(metin, encoding="utf-8")
    print(f"{brif['marka']}: {len(satirlar)} mesaj, {maliyet(satirlar, brif)} / {brif['butce']} TL. "
          f"Hariç: {dict(Counter(neden.values()))}")


def main():
    p = argparse.ArgumentParser(description="Kampanya listesi hazırlar (gönderim yapmaz)")
    p.add_argument("komut", choices=["hazirla", "uret"])
    p.add_argument("klasor", type=Path)
    p.add_argument("--analiz-tarihi", type=date.fromisoformat, help="Varsayılan: briften (başlangıçtan önceki gün)")
    a = p.parse_args()
    for akis in (sys.stdout, sys.stderr):
        akis.reconfigure(encoding="utf-8")
    try:
        {"hazirla": hazirla, "uret": uret}[a.komut](a.klasor, a.analiz_tarihi)
    except (Hata, FileNotFoundError) as e:
        sys.exit(f"HATA: {e}\nÇıktı yazılmadı.")


if __name__ == "__main__":
    main()
