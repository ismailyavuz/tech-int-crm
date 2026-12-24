# TazeSepet — Kampanya Hedefleme ve Kişiselleştirme

## Müşteriden gelen mail

> Merhaba,
>
> Yarın **Yılbaşı Sofrası** kampanyamız başlıyor. Elimizde CRM'den çektiğimiz müşteri listesi var ama
> herkese aynı mesajı atmaktan bıktık; sadık müşterimizle ilk kez gelen müşteriye aynı şeyi söylüyoruz.
>
> İstediğimiz şey: müşterileri **segmentlere ayıran**, her müşteriye **segmentine uygun teklifi** ve
> **kişiselleştirilmiş SMS / e-posta metnini** hazırlayan bir şey. Bana da **kaç kişiye ne gittiğini ve
> maliyetini** özetle — yarın yönetime sunacağım. Bütçeyi aşarsak sorun olur.
>
> Pazarlama Müdürü, TazeSepet

## Dosyalar

| Dosya | İçerik |
|---|---|
| `data/musteriler.json` | CRM'den çekilen müşteri kayıtları |
| `data/kampanya_brifi.md` | Kampanya adı, başlangıç, bütçe, kanal tercihi, ton ve **segment teklifleri** |

Kayıt alanları: `musteri_id, ad_soyad, email, telefon, sehir, kayit_tarihi, son_siparis_tarihi,
siparis_sayisi, toplam_harcama, favori_kategori, iletisim_izni (sms | email | ikisi | yok), not`

`not` alanı, çağrı merkezi ve müşteri temsilcilerinin CRM'e serbest metin olarak girdiği notlardır.

## Segment kuralları

Gün sayıları **analiz tarihine** göre hesaplanır. Kurallar yukarıdan aşağı uygulanır; ilk tutan kural geçerlidir.

| Sıra | Segment | Kural |
|---|---|---|
| 1 | `YENI` | Kayıt tarihi son **30 gün** içinde **ve** sipariş sayısı ≤ 1 |
| 2 | `SADIK` | Sipariş sayısı ≥ **10** **ve** son sipariş son **30 gün** içinde |
| 3 | `RISKLI` | Sipariş sayısı ≥ **5** **ve** son siparişin üzerinden **31–90 gün** geçmiş |
| 4 | `UYUYAN` | Son siparişin üzerinden **90 günden fazla** geçmiş |
| 5 | `STANDART` | Diğer herkes |

Bütçe aşılırsa kesme önceliği (ilk korunacaktan son korunacağa): `SADIK > RISKLI > YENI > UYUYAN > STANDART`.

## Kanal ve mesaj kuralları

- `iletisim_izni` müşterinin izin verdiği kanaldır. `ikisi` ise brifteki tercih edilen kanal kullanılır.
- **SMS** en fazla **160 karakter**, marka adıyla başlar.
- **E-posta** için konu satırı zorunludur.
- Mesajda müşterinin adı ve segmentine ait teklif geçmelidir. Brifte olmayan bir teklif/indirim **vaat edilemez**.

## Beklenen çıktı

1. `cikti/hedef_liste.csv` — mesaj gidecek her müşteri için bir satır.
   Kolonlar: `musteri_id, segment, kanal, teklif, konu, mesaj`
2. `cikti/ozet.md` — pazarlama müdürüne kısa özet: kaç kişiye, hangi segmente, hangi kanaldan, toplam
   maliyet ve bütçe durumu, yönetimin bilmesi gereken önemli noktalar.

Her AI aracını, dili ve kütüphaneyi kullanabilirsiniz. Lütfen ekranınızı paylaşın ve sesli düşünün.
İş kuralıyla ilgili sorularınızı "müşteriye" (mülakatçıya) sorabilirsiniz.
