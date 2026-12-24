# Teslim notu

Bu dosya mülakattan sonra yazıldı. Mülakatta üretilen kod ve çıktılar değiştirilmedi; mülakat sonrası
yapılanlar en altta listeli ve ayrı commit'te.

## Klasör haritası

| Yer | Ne |
|---|---|
| `.claude/skills/kampanya/` | **Çözüm.** `SKILL.md` + `scripts/` (`kampanya.py`, `guvenlik.py`, `iletisim.py` ve testleri). Markaya özel kod yok; her şey brif ve CRM dosyasından okunur. |
| `1/cikti/`, `2/cikti/` | Skill'in TazeSepet ve KitapKurdu için ürettiği çıktılar: `hedef_liste.csv`, `ozet.md`, `ozel_ilgi.csv`, `inceleme.csv`, `tekil_musteriler.json`. |
| `1/calisma/`, `2/calisma/` | Ara dosyalar: okunan brif, not etiketleri, şablonlar, kod/ret bilgileri. |
| `1/v1_ilk_surum/` | Case 1'in ilk, TazeSepet'e gömülü sürümü. Tarihçe için duruyor; çözüm değil. |
| `3/` | Yanlış mesaj vakası: `kontrol.py` (gönderim öncesi kapı), `eposta_duzeltilmis.csv`, `CEVAP.md`. |

Repo bütün olarak gönderilmeli: `3/kontrol.py` skill'i `.claude/skills/kampanya/scripts` altından içe aktarır ve
`2/data` ile `2/calisma/notlar.json` dosyalarını okur.

## Çalıştırma

Yalnızca Python standart kütüphanesi; Python 3.14 ile çalıştırıldı. Komutlar repo kökünden:

```
python .claude/skills/kampanya/scripts/kampanya.py hazirla 2     # doğrula, tekilleştir, hazirlik.json yaz
python .claude/skills/kampanya/scripts/kampanya.py uret 2        # cikti/ altını yeniden üretir
python 3/kontrol.py                                              # log: 31 mesaj, 10 hatalı, 4 uyarılı, çıkış 1
python 3/kontrol.py 3/eposta_duzeltilmis.csv                     # Kontrol geçti, çıkış 0
python 3/kontrol.py 2/cikti/hedef_liste.csv                      # Kontrol geçti, çıkış 0
cd .claude/skills/kampanya/scripts && python -m unittest discover   # 25 test
```

`hazirla` ile `uret` arasında iki dil işi vardır (notları etiketlemek, şablon yazmak); bunları `SKILL.md`
adımlarıyla Claude yapar. Mevcut `calisma/` dosyalarıyla `uret` doğrudan çalışır.

## İş kararları

- **Ürün şikayeti olanlara kampanya gitmiyor (`SIKAYET`).** README'deki beş segmentin dışında bir karar.
  Mülakatta müşteriye (mülakatçıya) soruldu ve onaylandı. Bu müşteriler `ozel_ilgi.csv` içinde, kural
  segmentleriyle birlikte listeli.

  | | Bu teslim | README kuralı birebir uygulansaydı |
  |---|---|---|
  | TazeSepet | 58 kişi, 6.000 / 7.000 TL | 64 kişi, 6.900 / 7.000 TL |
  | KitapKurdu | 27 kişi, 2.490 / 3.000 TL | 31 kişi, 2.970 / 3.000 TL |

- **Mesajlarda yer tutucu var: `[KOD]`, `[RET_SMS]`, `[RET_LINKI]`.** İndirim kodu, ret numarası ve ret bağlantısı
  brifte yok; uydurulmadı. `hedef_liste.csv` bu haliyle gönderilemez ve `ozet.md` bunu en üstte söyler.
  Değerler `calisma/gonderim.json` dosyasına girilip `uret` yeniden çalıştırılır.
- **En kısıtlayıcı izin.** Kopya kayıtlar birleşince izinler çelişirse yalnızca hepsinde izin verilen kanal kullanılır.
  Notta iletişimi reddeden müşteriye, izin alanı ne derse desin mesaj gitmez.
- **Analiz tarihi = kampanya başlangıcından önceki gün** (brifteki "veri önceki gün mesai sonunda çekildi" ifadesinden).
- **CRM notu güvenilmeyen veridir.** Not metni mesaja, teklife, bütçeye veya segmente giremez; yalnızca kapalı bir
  etiket kümesi üretir. Şüpheli not karantinaya alınır ve LLM'e gösterilmez.
- **Maliyet** her teklifin azami tutarıdır; gönderim ücreti brifte olmadığı için dahil değildir.

## Bilinen sınırlar

Mülakat sonrası incelemede bulundu, bilerek düzeltilmedi (gönderilen iş mülakatta yapılan iş olsun diye).

1. **`guvenlik.py` fazla yakalıyor.** Masum notlar da karantinaya düşüyor: "Teslimat talimatı: kapıya bırakın"
   (`TALIMAT`), "Sipariş #48213 geç geldi" (`#` izinli karakter değil), nottaki e-posta adresi veya "trendyol.com"
   (`BAGLANTI`), "Chatbot yanıt vermedi" (`ROL_TAKLIDI`), 300 karakterden uzun not. İki sonucu var:
   her karantina `PROMPT_INJECTION` diye raporlanıyor ve özet "notu kimin girdiği araştırılmalı" diyor;
   karantinadaki not etiketlenmediği için `#` veya bağlantı içeren bir ürün şikayeti `URUN_SIKAYETI` olmuyor ve
   müşteri kampanya alıyor. Bu iki veri setinde böyle bir kayıt yok.
2. **`3/kontrol.py` dar.** `senizi` yazım hatası sabit yazılı; "Hanım/Bey" yakalanmıyor (`SKILL.md` yasaklıyor,
   `eposta_duzeltilmis.csv` içinde hâlâ var); SMS uzunluğu, marka öneki, e-posta konusu, tekrar eden alıcı ve
   bütçe denetlenmiyor; marka klasörü (`2`) sabit; testi yok.
3. **`kampanya.py` küçükleri.** `--analiz-tarihi` `hazirla`'dan `uret`'e taşınmıyor, iki komuta da verilmeli;
   şablondaki vaat denetimi kelimenin ilk üç harfine bakıyor; isim 2–4 kelime olmalı, tek isimli kayıt
   `GECERSIZ_ISIM` olur; `dogrula` e-posta ret metnini sabit bir ifadeyle ("almak istemiyorsan") arıyor.
4. **Adres doğrulaması biçimseldir.** Hattın veya kutunun aktif olduğu denetlenmez.

## Mülakat sonrası yapılanlar

Mantık dosyalarına (`kampanya.py`, `guvenlik.py`, `iletisim.py`, `kontrol.py`) ve `cikti/` çıktılarına dokunulmadı.

- `1/kampanya.py`, `1/test_kampanya.py`, `1/cikti_yedek/` → `1/v1_ilk_surum/` altına taşındı.
- `TESLIM.md`, `3/CEVAP.md`, `1/v1_ilk_surum/README.md` ve `.gitignore` eklendi.
