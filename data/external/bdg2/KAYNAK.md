# BDG2 su sayacı verisi

- **Kaynak:** Building Data Genome Project 2, https://github.com/buds-lab/building-data-genome-project-2
- **Makale:** Miller vd., "The Building Data Genome Project 2", *Scientific Data* 7, 368 (2020).
- **Lisans:** CC BY-SA 4.0. Atıf zorunlu. Türetilmiş veri paylaşılırsa aynı lisansla paylaşılmalı.
- **İndirme:** 22 Kasım 2026. Dosyalar `data/meters/cleaned/water_cleaned.csv` ve `data/metadata/metadata.csv`.

## İçerik (kendi incelememiz)

- 146 binada su sayacı, saatlik, 2016-01-01 → 2017-12-31 (17.544 saat).
- 3 yerleşke: Panther (100 bina, ABD/Doğu), Bobcat (30, ABD/Dağ), Wolf (16, İrlanda; metadata'da "College/University").
- 129 binada veri doluluğu %90'ın üstünde.
- Projede kullanılan: Panther'deki 29 yurt binası (`sub_primaryspaceusage` = Residence Hall).

## Bilinen sorunlar

- **Birim belgelenmemiş.** Wiki "kWh" diyor. Bir yurtta kişi başı günlük 64–89 birim çıkıyor; galon kabul edilirse 240–340 L/kişi/gün eder ve ABD için makul. Biz yalnızca deseni kullandığımız için birim sonucu etkilemiyor.
- **Saat dilimi belgelenmemiş.** Yerel saat varsayıldı: en düşük tüketim 05:00'te.
- ABD akademik takvimi Türkiye'ninkinden farklı. Günlük seviye bu yüzden veriden alınmıyor (bkz. `aquavault/bdg2.py`).

## Veriden çıkan bulgular (Panther, 29 yurt)

- Hafta içi en düşük tüketim 05:00–06:00, ilk tepe 09:00, sonra gece yarısına kadar yüksek bir plato.
- Hafta sonu tüketimi hafta içinin **%76**'sı. Varsayımsal desenimiz %8 artış öngörüyordu.
- Aylık seviye (yıllık ortalama = 1): Mayıs 0,31 · Haziran 0,35 · Aralık 0,61 · Ekim 1,47. Dönem tatillerinde yurt tüketimi üçte bire iniyor.
