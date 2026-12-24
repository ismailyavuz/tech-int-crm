# Case 1, ilk sürüm (tarihçe)

Mülakatta case 1 için yazılan ilk çözüm: TazeSepet değerleri (bütçe, teklifler, şablonlar) kodun içinde.
Case 2 ile birlikte yerini markadan bağımsız skill aldı: `.claude/skills/kampanya/`. Geçerli çıktılar `1/cikti/` altında.

- `kampanya.py`, `test_kampanya.py`: mülakattaki halleriyle, değiştirilmeden.
- `cikti/`: bu sürümün ürettiği çıktı (eski adı `1/cikti_yedek/`).

Dosyalar mülakattan sonra `1/` altından buraya taşındı. `kampanya.py` veriyi kendi klasöründeki `data/` altında
arar; bu yüzden buradan çalışmaz. Çalıştırmak için değil, ilk iterasyonu göstermek için duruyor.
Testler veri dosyasına ihtiyaç duymaz: `python -m unittest discover` (8 test).
