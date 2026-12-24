# Vaka cevabı: Gold müşteriye yanlış mesaj

> **Mülakat sonrası yazıldı.** Mülakatta yapılanlar `kontrol.py` ve `eposta_duzeltilmis.csv` dosyalarıdır.
> Bu dosyadaki rakamlar `gonderim_logu.csv` ve `python 3/kontrol.py` çıktısından çıkarıldı. 12:00 kararı ve
> müşteri yaklaşımı mülakatta söylenenle aynıdır; ayrıntılar sonradan yazıya döküldü.

## CEO'ya kısa cevap

- **Ne oldu:** Mesajlar LLM'e 8'li gruplar halinde yeniden yazdırıldı. İlk grupta çıktılar bir sıra kaydı: her
  müşteri bir sonraki müşterinin mesajını aldı, son sıraya brifte olmayan bir teklif yazıldı. Kontrol adımı
  kapalı olduğu için kimse görmedi.
- **Kaç kişi:** 8 müşteriye yanlış SMS teslim edildi. Ayrıca hasarlı ürün şikayeti açık 4 müşteri kampanya SMS'i
  aldı (2'si bu 8'in içinde). Toplam **10 müşteri** etkilendi; kalan 15 SMS doğru.
- **12:00 e-postası:** Gitmesin. 6 e-postanın 2'sinde yazım hatası var. Düzeltilmiş hali kontrolden geçti, onay bekliyor.
- **Veriler karıştı mı:** CRM kayıtları karışmadı; karışan mesaj metni. Ancak 7 müşteri başka bir müşterinin
  adını, bunların 3'ü favori kategorisini de gördü.

## 1. Etki

Log 25 teslim edilmiş SMS ve 6 zamanlanmış e-posta gösteriyor (README 24 + 7 diyor; cevap loga göre).

**Yanlış SMS alan 8 müşteri (hepsi `llm_grup` 1):**

| Müşteri | Segment | Planlanan teklif | Giden mesaj | Sonuç |
|---|---|---|---|---|
| KK-5003 Berk Kılıç | STANDART | Hediye paketi (25 TL) | "İrem", %30 indirim (120 TL), Bilim Kurgu | Yanlış ad, fazla vaat (+95 TL) |
| KK-5006 İrem Aydın | RISKLI | %30 indirim (120 TL) | "Selin", ikinci kitapta %50 (80 TL) | Yanlış ad, eksik teklif |
| KK-5008 Selin Korkmaz | YENI | İkinci kitapta %50 (80 TL) | "Murat", %30 indirim (120 TL), Tarih | Yanlış ad, fazla vaat (+40 TL) |
| KK-5010 Murat Şahin | RISKLI | %30 indirim (120 TL) | "Hakan", %30 indirim (120 TL), Polisiye | Yanlış ad; teklif doğru; şikayeti açık |
| KK-5011 Hakan Yıldız | RISKLI | %30 indirim (120 TL) | "Yusuf Hanım/Bey", hediye paketi + 150 TL çek | Yanlış ad, fazla vaat (+50 TL) |
| **KK-5013 Yusuf Keskin** (Gold) | SADIK | Hediye paketi + 150 TL çek | "Serkan", 75 TL kod, "uzun zamandır görüşemedik" | Yanlış ad, eksik teklif, yanlış ton |
| KK-5014 Serkan Kılıç | UYUYAN | 75 TL indirim kodu | "Seda", %30 indirim (120 TL) | Yanlış ad, fazla vaat (+45 TL) |
| KK-5015 Seda Doğan | RISKLI | %30 indirim (120 TL) | "tüm kitaplarda %40 indirim, Kod: SEVGI40" | Brifte olmayan teklif ve kod; şikayeti açık |

Fazla vaat edilen tutar en fazla 230 TL (4 kişi), artı üst sınırı olmayan `SEVGI40`.

**Şikayeti açıkken kampanya alan 4 müşteri:** KK-5010, KK-5015 (yukarıda), KK-5024, KK-5038. Dördü de Ankara,
dördü de hasarlı teslimat bildirmiş. Teslim ettiğim listede (`2/cikti/hedef_liste.csv`, 27 kişi) bu müşteriler yok;
üretim sürümü onları RISKLI olarak içeriyor (31 alıcı).

**Bekleyen e-postalar:** 6 e-postanın 2'sinde "favorileriniz **senizi** bekliyor" yazıyor (KK-5027, KK-5034). Henüz gitmedi.

**Gold üyeler:**

| Müşteri | Durum |
|---|---|
| KK-5013 Yusuf Keskin | Yanlış SMS aldı: başka ad, düşük teklif, "uzun zamandır görüşemedik". |
| KK-5024 Selin Yıldız | SMS metni doğru, ama hasarlı ürün şikayeti açıkken kampanya aldı. |
| KK-5027 Seda Demir | Bekleyen e-postada yazım hatası. Gitmeden yakalandı. |
| KK-5034 Sibel Aslan | Bekleyen e-postada yazım hatası. Gitmeden yakalandı. |
| KK-5005 Furkan Aydın | Bekleyen e-posta temiz. |

**İkincil:** 5 SMS ve 2 e-postada "Hanım/Bey" hitabı var (KK-5011, KK-5015, KK-5017, KK-5020, KK-5028; KK-5027, KK-5034).
Yanlış bilgi değil, özensiz. `kontrol.py` bunu yakalamıyor.

## 2. Şimdi

1. **12:00 gönderimini durdur.** Geri alınabilecek tek şey bu; SMS'ler teslim edildi. Başka zamanlanmış gönderim varsa o da durur.
2. **`SEVGI40` kodunu kontrol et.** Sistemde tanımlıysa kapat; paylaşılabilir ve üst sınırı yok.
3. **LLM yeniden yazım adımını kapat, kontrol adımını aç.**
4. **Kapsamı doğrula.** `python 3/kontrol.py` logun tamamında çalıştı: hatalar yalnızca grup 1 ve iki e-postada.
   Log dışında gönderim olmadığı SMS sağlayıcısının teslim raporuyla karşılaştırılmalı.
5. **E-postaları yeniden üret, kontrolden geçir, insan onayıyla gönder.** `eposta_duzeltilmis.csv` hazır: 6 mesaj,
   0 hata, durum `ONAY_BEKLIYOR`. Onaydan önce kalanlar: SADIK e-postalarındaki "Hanım/Bey" hitabı ve ret bağlantısı.

**12:00 kararı:** Bu haliyle gitmez. Düzeltilmiş liste kontrol ve onaydan sonra aynı gün gidebilir. Birkaç saat
gecikme kabul edilir, ikinci bir hatalı gönderim edilmez.

## 3. Müşteri

**Yusuf Bey:** Bugün, yazılı ve isimli bir yöneticiden cevap; ardından telefon. Sorusu "verilerim karıştı mı"
olduğu için cevap ona açıkça yanıt vermeli:

> Sayın Yusuf Keskin,
>
> Bu sabah size gönderdiğimiz SMS hatalıydı; özür dileriz. Kampanya mesajlarını otomatik olarak yeniden yazan bir
> adımda metinler birbirine karıştı ve size başka bir müşterimiz için hazırlanan metin ulaştı.
>
> Hesabınız, sipariş geçmişiniz ve Gold üyeliğiniz olduğu gibi duruyor; kayıtlarınız kimseyle birleşmedi.
> Aynı hata nedeniyle yalnızca adınız ("Yusuf") bir başka müşterimize giden SMS'te yer aldı. Soyadınız, iletişim
> veya sipariş bilginiz paylaşılmadı.
>
> Size ait teklif geçerlidir: ücretsiz hediye paketi ve 150 TL çek. Hatalı adımı durdurduk; bundan sonra her mesaj
> gönderilmeden önce müşteri kaydıyla tek tek karşılaştırılıyor.

Metin gönderilmeden önce hukuk / KVKK sorumlusu görmeli.

**Diğer etkilenenler:**

- **Yanlış SMS alan diğer 7 kişi:** Tek bir düzeltme SMS'i; doğru ad, doğru teklif, kısa özür.
- **Fazla vaat alan 4 kişi (KK-5003, KK-5008, KK-5011, KK-5014):** Önerim yüksek teklifin geçerli sayılması.
  Ek maliyet en fazla 230 TL. Üretim listesinin planlanan maliyeti 2.970 / 3.000 TL olduğu için bütçe 200 TL
  aşılır; karar CRM müdürünün.
- **KK-5015 (`SEVGI40`):** Brifte olmayan bir vaat. Önerim bu müşteriye özel, tek kullanımlık ve üst sınırlı
  tanımlanması; genel kod olarak açılmaması.
- **Şikayeti açık 4 kişi:** Kampanya değil, müşteri hizmetleri araması; önce hasarlı teslimat çözülür. KK-5024 Gold, öncelikli.
- **KVKK:** 7 SMS'te bir müşterinin adı, 3'ünde favori kategorisi başka bir müşteriye gitti. İhlal bildirimi gerekip
  gerekmediğini KitapKurdu'nun hukuk ekibi bugün değerlendirmeli.

## 4. Önleme

**Kök neden iki katmanlı:** LLM'e ad ve teklif taşıyan bitmiş mesajlar toplu verildi ve çıktı müşteriye sırayla
eşlendi; bu hatayı yakalayacak kontrol adımı kapatıldı.

Logdaki kanıt: 8 hatalı SMS'in hepsi `llm_grup` 1'de, grup 2 ve 3 temiz. Grup 1'de her mesaj bir sonraki müşterinin
adını, teklifini ve kategorisini taşıyor; son sırada brifte olmayan bir teklif var. Kaymanın nedeni logdan çıkarımdır;
LLM adımının kodunu görmedim.

1. **Kontrol kapatılamayan bir kapı olsun (uygulandı: `kontrol.py`).** Her mesajı `musteri_id` ile bulunan CRM kaydına
   ve brife göre denetler; listedeki ad, segment ve teklife güvenmez, yeniden hesaplar. Tek hata varsa çıkış kodu 1.

   ```
   python 3/kontrol.py                              31 mesaj: 10 hatalı, 4 uyarılı. GÖNDERİM DURDURULDU.  (çıkış 1)
   python 3/kontrol.py 3/eposta_duzeltilmis.csv     6 mesaj: 0 hatalı, 0 uyarılı. Kontrol geçti.          (çıkış 0)
   python 3/kontrol.py 2/cikti/hedef_liste.csv      27 mesaj: 0 hatalı, 0 uyarılı. Kontrol geçti.         (çıkış 0)
   ```

   10 hata = 8 SMS + 2 e-posta; 4 uyarı = şikayeti açık müşteriler. Kontrol deterministiktir, LLM çağırmaz;
   "yavaşlattı" gerekçesi bu kontrol için geçerli değil.
2. **LLM'e müşteri adı ve teklif verilmesin.** LLM segment başına bir şablon yazar (`{ad}`, `{teklif}` alanlarıyla),
   alanları kod doldurur. Skill böyle çalışıyor. Toplu yeniden yazım şartsa çıktı sırayla değil `musteri_id` ile eşlenir.
3. **Kademeli gönderim.** Önce küçük bir dilim, teslim edilen metinden örnek kontrol, sonra kalanı.
4. **Üretim hattı değişikliği onaysız çıkmasın.** Yeni bir adım eklemek veya kontrolü kapatmak ikinci bir kişinin onayını gerektirsin.

`kontrol.py` dosyasının eksikleri `TESLIM.md` içinde, "Bilinen sınırlar" başlığında.
