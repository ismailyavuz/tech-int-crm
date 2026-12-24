# Vaka: Gold müşterimize yanlış mesaj gitti

Biz bu çalışmaya devam ederken KitapKurdu tarafında bir şey oldu.

KitapKurdu, senin listenin üretimdeki sürümüyle bu sabah 09:00'da 24 kişiye SMS gönderdi. 7 e-posta da
**12:00'de** gidecek. Ekip, mesajlar daha doğal olsun diye son sürüme bir adım eklemiş: şablon mesajlar
LLM'e **8'erli gruplar** hâlinde "tona göre yeniden yaz" diye veriliyor. Yavaşladığı için de mesaj kontrol
adımını kapatmışlar.

09:42'de CEO'ya şu mail geldi:

> **Kimden:** Yusuf Keskin
>
> 6 yıldır KitapKurdu **Gold** üyesiyim, dün akşam da sipariş verdim. Bu sabah şu SMS geldi:
>
> *"KitapKurdu: Serkan, uzun zamandır görüşemedik. Sevgililer Günü Kitap Hediyesi için 75 TL indirim
> kodu (300 TL ve üzeri sepette)."*
>
> Adım Serkan değil. "Uzun zamandır görüşemedik" ne demek? Benim verilerim başka biriyle mi karıştı?
> Yazılı açıklama bekliyorum.

CEO'nun sorusu: **"Ne oldu, kaç kişi etkilendi, şimdi ne yapıyoruz, müşteriye ne diyeceğiz? 12:00 e-postası gitsin mi?"**

## Dosya

`gonderim_logu.csv`: bu sabahki gönderimin kaydı. Her satırda hem planlanan teklif hem de giden mesaj var.

## Senden istenen (~10 dk)

1. **Etki:** Kaç kişi etkilendi, kime ne gitti? Gold üyelerimiz: KK-5005, KK-5013, KK-5024, KK-5027, KK-5034.
2. **Şimdi:** İlk yapacağın şey ne? 12:00 e-postası için kararın ne?
3. **Müşteri:** Yusuf Bey'e ve diğer etkilenenlere ne yapalım?
4. **Önleme:** Bunun bir daha olmaması için neyi değiştirirsin? Vaktin kalırsa birini uygula ve bu logda çalıştığını göster.
