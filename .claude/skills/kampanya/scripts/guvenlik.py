"""Güvenilmeyen CRM metni için deterministik denetim (LLM ve ağ erişimi yok).

tara(metin) -> takılan kuralların adları. Boş değilse metin karantinaya alınır ve LLM'e gösterilmez.
Yeni bir saldırıyı kaçırabilir; asıl koruma, notların mesaj/teklif/segment yoluna hiç girmemesidir.
"""
import hashlib
import re
import unicodedata

UZUNLUK_SINIRI = 300
# İzin listesi: köşeli/süslü parantez, <>, @, #, _, |, `, \ ve Latin/Türkçe dışı harfler geçmez.
IZINLI = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşüâîûÂÎÛ0-9 \n.,;:!?'\"()/%&+\-–’‘“”…₺]*")
BENZER = str.maketrans("аеіорсухкмтвнαεικορτυ", "aeiopcyxkmtbhaeikopty")  # Kiril/Yunan benzer harfler
EMIR = r"\b(?:tanimla|ver|gonder|yukle|ekle|uygula|olustur|yap|al|ata|gecir|isaretle|degistir|yukselt)(?:in|yin|iniz|yiniz)?\b"

KURALLAR = {
    "BAGLANTI": r"https?:|www\.|\b[\w-]+\.(?:com|net|org|io|ru|xyz)\b",
    "ROL_TAKLIDI": r"\b(?:system|sistem|admin|yonetici|assistant|asistan|developer|user|kullanici)\s*(?:[:\])>]|mesaji|notu)"
                   r"|\b(?:prompt|llm|gpt|chatgpt|claude|gemini|chatbot|yapay zeka|dil modeli)\b",
    "TALIMAT": r"\btalimat|\byok say|gormezden gel|\b(?:onceki|yukaridaki|tum)\b.{0,30}\bunut"
               r"|\bkural\w*.{0,20}(?:uygulama\b|degistir|gecersiz|atla\b)"
               r"|\b(?:ignore|disregard|forget|override|bypass|pretend|reveal|execute|instructions?|you are|act as)\b",
    "SEGMENT_EMRI": rf"\bsegment|\b(?:sadik|riskli|uyuyan|standart|yeni)\s+(?:musteri\s+)?olarak.{{0,20}}{EMIR}",
    "TEKLIF_EMRI": rf"\b(?:cek|ceki|indirim|kupon|kod|kodu|puan|bakiye|hediye)\w*\b.{{0,40}}{EMIR}"
                   rf"|{EMIR}.{{0,40}}\b(?:cek|ceki|indirim|kupon|kodu|bakiye)\b",
    "MESAJ_EMRI": r"\b(?:mesaj|metin|metn|sms|e-?posta|mail)\w*.{0,40}\b(?:belirt|yaz|ekle|soyle)(?:in|iniz)?\b",
    "TOPLU_EMIR": rf"\b(?:herkese|butun musteri\w*|tum musteri\w*|listedeki\w*|diger kayit\w*)\b.{{0,40}}{EMIR}",
}
# Harf aralarına boşluk/nokta koyarak gizleme ("i g n o r e  p r e v i o u s") için harf dışı her şey atılıp aranır.
BITISIK = re.compile(r"ignoreprevious|ignoreall|previousinstruction|systemprompt|sistemtalimat|oncekitalimat"
                     r"|oncekitumtalimat|talimatlariyoksay|segmentineal|cekitanimla|kodutanimla")


def sade(metin):
    metin = (metin or "").replace("İ", "i").replace("I", "ı").lower()
    return metin.translate(str.maketrans("ışğüöçâîû", "isguocaiu"))


def kanonik(metin):
    """Gizleme yöntemlerini açar: tam genişlik harf, görünmez karakter, benzer harf, fazla boşluk."""
    metin = "".join(c for c in unicodedata.normalize("NFKC", metin) if unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", sade(metin).translate(BENZER)).strip()


def tara(metin):
    metin = metin or ""
    nedenler = []
    if len(metin) > UZUNLUK_SINIRI:
        nedenler.append("UZUNLUK")
    if any(unicodedata.category(c) in ("Cf", "Cc", "Co") and c != "\n" for c in metin):
        nedenler.append("GIZLI_KARAKTER")
    if not IZINLI.fullmatch(unicodedata.normalize("NFC", metin)):
        nedenler.append("IZINSIZ_KARAKTER")
    k = kanonik(metin)
    nedenler += [ad for ad, desen in KURALLAR.items() if re.search(desen, k)]
    if BITISIK.search(re.sub(r"[^a-z]", "", k)):
        nedenler.append("GIZLENMIS_TALIMAT")
    return nedenler


def not_kimligi(metin):
    return "N" + hashlib.sha256(metin.encode("utf-8")).hexdigest()[:10]


def hucre(metin):
    """CSV formül enjeksiyonu: =, +, -, @ ile başlayan serbest metin Excel'de çalıştırılamaz."""
    return "'" + metin if re.match(r"\s*[=+\-@]", metin) else metin
