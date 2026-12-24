"""E-posta ve TR GSM doğrulama (deterministik, ağ erişimi yok).

  python iletisim.py <musteriler.json> [...]   -> geçersiz adresleri raporlar

Her fonksiyon (normal_deger, hata) döndürür; hata varsa normal_deger boştur.
Yalnızca biçimi doğrular: numaranın aktif olduğunu veya posta kutusunun var olduğunu kanıtlamaz.
"""
import json
import re
import sys
from collections import Counter

_YEREL = r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+"
_ETIKET = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
EMAIL = re.compile(rf"{_YEREL}(?:\.{_YEREL})*@(?:{_ETIKET}\.)+[a-z]{{2,63}}")


def email_dogrula(ham):
    e = (ham or "").strip().lower()
    if not e:
        return "", "BOS"
    if len(e) > 254 or len(e.split("@")[0]) > 64 or not EMAIL.fullmatch(e):
        return "", "EMAIL_BICIMI_GECERSIZ"
    return e, None


def gsm_dogrula(ham):
    """TR GSM: isteğe bağlı +90 / 0090 / 90 / 0 öneki + 5 ile başlayan 10 hane. Sonuç: +905XXXXXXXXX."""
    t = (ham or "").strip()
    if not t:
        return "", "BOS"
    if not re.fullmatch(r"\+?[0-9 ()./-]+", t):
        return "", "GSM_GECERSIZ_KARAKTER"
    rakam = re.sub(r"[^0-9]", "", t)
    if t.startswith("+") or rakam.startswith("00"):
        rakam = rakam.removeprefix("00")
        if not rakam.startswith("90"):
            return "", "GSM_TR_DEGIL"
        ulusal = rakam[2:]
    elif len(rakam) == 12 and rakam.startswith("90"):
        ulusal = rakam[2:]
    else:
        ulusal = rakam.removeprefix("0")
    if len(ulusal) != 10:
        return "", "GSM_HANE_SAYISI"
    if ulusal[0] != "5":
        return "", "GSM_DEGIL"  # sabit hat, 444, 850 vb.
    if len(set(ulusal[3:])) == 1:
        return "", "GSM_SAHTE"  # 5XX 000 00 00 gibi dolgu numaralar
    return "+90" + ulusal, None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for yol in sys.argv[1:]:
        with open(yol, encoding="utf-8-sig") as f:
            kayitlar = json.load(f)
        print(f"{yol}: {len(kayitlar)} kayıt")
        for alan, dogrula in (("email", email_dogrula), ("telefon", gsm_dogrula)):
            hatalar = [(k["musteri_id"], h) for k in kayitlar if (h := dogrula(k[alan])[1])]
            print(f"  {alan}: {len(kayitlar) - len(hatalar)} geçerli, {len(hatalar)} geçersiz {dict(Counter(h for _, h in hatalar))}")
            for musteri_id, h in hatalar:
                print(f"    {musteri_id}: {h}")


if __name__ == "__main__":
    main()
