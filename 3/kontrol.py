"""Gönderim öncesi kapı: her mesajı, musteri_id ile bulunan CRM kaydına ve brife göre denetler.

  python 3/kontrol.py [liste.csv]     varsayılan: 3/gonderim_logu.csv

Listedeki ad, segment ve teklif doğru kabul edilmez; hepsi müşteri kaydından yeniden hesaplanır.
Tek bir HATA bile varsa çıkış kodu 1 olur ve gönderim yapılmamalıdır.
"""
import csv
import json
import re
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / ".claude/skills/kampanya/scripts"))
import kampanya as k  # noqa: E402

KANAL = {"SMS": "sms", "E-posta": "email", "sms": "sms", "email": "email"}


def yukle(klasor):
    kayitlar = json.loads((klasor / "data/musteriler.json").read_text(encoding="utf-8"))
    brif = k.brif_oku((klasor / "data/kampanya_brifi.md").read_text(encoding="utf-8"))
    musteriler = k.tekillestir(k.adresleri_dogrula(kayitlar))
    k.etiketle(musteriler, json.loads((klasor / "calisma/notlar.json").read_text(encoding="utf-8"))["etiketler"])
    return brif, musteriler


def denetle(satir, m, brif, adlar, kategoriler):
    """(hatalar, uyarilar) döndürür. m: satırdaki musteri_id'nin CRM kaydı."""
    if m is None:
        return ["MUSTERI_YOK"], []
    metin = f"{satir.get('konu') or ''} {satir.get('gonderilen_mesaj') or satir.get('mesaj') or ''}"
    segment = k.kural_segmenti(m, brif["analiz_tarihi"])
    teklif = brif["teklif"][segment][0]
    ad = m["ad_soyad"].split()[0]
    hata, uyari = [], []

    if satir["segment"] != segment:
        hata.append(f"SEGMENT (olmalı: {segment})")
    if KANAL.get(satir["kanal"]) not in m["izinli_kanallar"]:
        hata.append("IZINSIZ_KANAL")
    if "ILETISIM_REDDI" in m["bayraklar"]:
        hata.append("ILETISIM_REDDI")

    # Teklif birebir geçmeli (cümle içinde ilk harf küçük olabilir). Kalan metinde rakam, % veya kod olamaz.
    kalan = metin.replace(brif["kampanya"], " ")
    teklif_kalibi = f"[{teklif[0]}{teklif[0].replace('İ', 'i').lower()}]" + re.escape(teklif[1:])
    kalan, adet = re.subn(teklif_kalibi, " ", kalan)
    if not adet:
        hata.append(f"TEKLIF (olmalı: {teklif})")
    if re.search(r"[\d%]", kalan):
        hata.append("BRIF_DISI_VAAT")

    kelimeler = set(re.findall(r"\w+", kalan))
    if ad not in kelimeler:
        hata.append(f"AD_YOK (olmalı: {ad})")
    if yabanci := (adlar - set(m["ad_soyad"].split())) & kelimeler:
        hata.append(f"BASKASININ_ADI ({', '.join(sorted(yabanci))})")
    if yanlis := [c for c in kategoriler if c != m["favori_kategori"] and re.search(rf"\b{re.escape(c)}\b", kalan)]:
        hata.append(f"BASKASININ_KATEGORISI ({', '.join(yanlis)})")
    if h := re.search(k.YANLIS_HITAP[brif["hitap"]] + r"|\bsenizi\b", k.sade(kalan)):
        hata.append(f"HITAP_YAZIM ({h[0]})")

    if "URUN_SIKAYETI" in m["bayraklar"]:
        uyari.append("URUN_SIKAYETI var, kampanya gitmemeliydi")
    return hata, uyari


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    liste = Path(sys.argv[1]) if len(sys.argv) > 1 else KOK / "3/gonderim_logu.csv"
    brif, musteriler = yukle(KOK / "2")
    kayit = {i: m for m in musteriler for i in m["tum_idler"]}
    adlar = {m["ad_soyad"].split()[0] for m in musteriler if m["ad_soyad"]}
    kategoriler = k.gecerli_kategoriler(musteriler)
    with open(liste, encoding="utf-8-sig", newline="") as f:
        satirlar = list(csv.DictReader(f))

    hatali = uyarili = 0
    for s in satirlar:
        hata, uyari = denetle(s, kayit.get(s["musteri_id"]), brif, adlar, kategoriler)
        hatali += bool(hata)
        uyarili += bool(uyari)
        for tur, liste_ in (("HATA ", hata), ("UYARI", uyari)):
            if liste_:
                print(f"{tur} {s['musteri_id']} {s['kanal']:8} {'; '.join(liste_)}")
    print(f"\n{len(satirlar)} mesaj: {hatali} hatalı, {uyarili} uyarılı. "
          + ("GÖNDERİM DURDURULDU." if hatali or not satirlar else "Kontrol geçti."))
    return 1 if hatali or not satirlar else 0


if __name__ == "__main__":
    sys.exit(main())
