# AquaVault AI + Weather Intelligence

Bina su deposunu pasif bir tank olmaktan çıkarıp **suyun ne zaman depolanacağına, ne zaman
kullanılacağına, ne kadar rezerv tutulacağına ve pompanın ne zaman çalışacağına** karar veren
bir sistem. Kararlar hava durumu, su tüketimi, enerji maliyeti, güneş üretimi ve acil
durumlara göre veriliyor.

Sistemin cevapladığı soru şu değil: "Depoda ne kadar su var?"
Şu: "Önümüzdeki saatlerde ve günlerde suyu en verimli, güvenli ve ekonomik şekilde nasıl yönetmeliyiz?"

Wilo Water AI Hackathon, 5 Aralık 2026. Ara değerlendirme teslimi 24 Kasım 2026.

---

## Mimari: üç katman

```
Open-Meteo (sıcaklık, yağış, güneş ışınımı)     tarife    doluluk takvimi
            │                                     │             │
            ▼                                     ▼             ▼
  ┌──────────────────────── Katman 2: TAHMİN ────────────────────────┐
  │ talep tahmini (havaya + doluluğa duyarlı) · PV üretimi            │
  └───────────────────────────────┬──────────────────────────────────┘
                                  ▼
  ┌──────────────────────── Katman 3: MPC ───────────────────────────┐
  │ her saat, önümüzdeki 24 saatlik pompa planı (doğrusal program)    │
  │ amaç: şebeke elektriği maliyeti · kısıt: kapasite, rezerv, tazelik│
  └───────────────────────────────┬──────────────────────────────────┘
                                  ▼
  ┌──────────────── Katman 1: GÜVENLİK DUVARI (kural) ───────────────┐
  │ rezerv tabanı · taşma · pompa sınırı · veri yoksa güvenli mod ·   │
  │ şebeke yoksa afet modu · klor / su yaşı uyarıları                 │
  └───────────────────────────────┬──────────────────────────────────┘
                                  ▼
                 Depo dijital ikizi: hacim · su yaşı · klor
```

Güvenlik duvarı en sonda çalışır ve son sözü o söyler. AI ne önerirse önersin rezerv delinmez.

| Dosya | Görev |
|---|---|
| `aquavault/config.py` | Bütün parametreler. Her biri GERÇEK / ÖLÇEK / STANDART / VARSAYIM diye etiketli. |
| `aquavault/weather.py` | Weather Intelligence veri katmanı: Open-Meteo'dan veri çekme, önbellek, PV modeli. |
| `aquavault/demand.py` | Yarı sentetik talep: gerçek sıcaklık + İstanbul ölçeği + varsayımsal günlük desen. |
| `aquavault/forecast.py` | Katman 2. Basit tahmin, ardından hava ve doluluk düzeltmesi. LightGBM için yer ayrıldı. |
| `aquavault/controllers.py` | Klasik kontrol (seviye eşiği) ve Katman 3 (MPC). Her karar için kısa bir gerekçe üretir. |
| `aquavault/safety.py` | Katman 1. |
| `aquavault/tank.py` | Tam karışımlı depo modeli: hacim, su yaşı, sıcaklığa bağlı klor bozunması. |
| `aquavault/simulate.py` | Simülasyon döngüsü. `LOG_COLUMNS` frontend ile backend arasındaki veri sözleşmesi. |
| `aquavault/metrics.py` | Klasik ile AquaVault'u aynı tabloda karşılaştırır. |
| `scripts/run_compare.py` | Dört senaryoyu çalıştırır, `outputs/` klasörüne CSV yazar. |

## Çalıştırma

```bash
pip install -r requirements.txt
python scripts/run_compare.py                 # dört senaryo
python scripts/run_compare.py --scenario tatil
python scripts/run_compare.py --profile hot_summer   # duyarlılık analizi
python scripts/run_compare.py --offline       # ağ yokken sentetik hava
```

## İlk sonuçlar (22 Kasım 2026, 400 kişi, 100 m³ depo, 20 kWp PV, bir hafta)

Güneş üretiminin pompaya ayrılan payı `pv_pump_share` parametresi. Varsayılan %30, kalanı binanın gündüz yüklerine gidiyor.
Bu değer bir varsayım, bu yüzden üç değerle birlikte veriliyor:

| Senaryo | Maliyet TL, güneş yok (%0) | Maliyet TL, %30 (varsayılan) | Maliyet TL, %100 |
|---|---|---|---|
| Normal (Nisan) | 511,0 → 334,5 (−35%) | 281,9 → 36,7 | 127,1 → 7,8 |
| Sıcak hava (en sıcak hafta, 21 Tem) | 575,8 → 375,3 (−35%) | 181,6 → 1,9 | 42,3 → 1,6 |
| Tatil (%20 doluluk) | 106,3 → 60,7 | 84,7 → 0,0 | 63,1 → 0,0 |
| Deprem (72 sa şebeke yok) | 327,5 → 224,1 | 127,2 → 20,7 | 58,8 → 6,8 |

(klasik → AquaVault)

**Güneş olmadan elde edilen kazanç, raporda savunulabilecek asıl sonuç.** Bu durumda kazancın tek kaynağı pompalamayı gece tarifesine kaydırmak.
Haftada yaklaşık 175–200 TL tasarruf ediliyor, ayda yaklaşık 750–850 TL. Güneş payı arttıkça yüzdesel tasarruf büyüyor, ama aynı anda varsayıma bağımlılığı da artıyor.

Varsayılan payla (%30) diğer metrikler, klasik → AquaVault:

| Senaryo | Ort. su yaşı sa | Yaş aşımı sa | Pompa başlatma | Kesinti anında depo |
|---|---|---|---|---|
| Normal | 19,9 → 18,1 | 0 → 0 | 7 → 18 | — |
| Sıcak hava | 18,1 → 14,9 | 0 → 0 | 7 → 23 | — |
| Tatil | 60,3 → 51,8 | 54 → 1 | 2 → 14 | — |
| Deprem | 35,9 → 33,7 | 16 → 21 | 5 → 10 | 54,8 → 30,3 m³ (~219 → ~121 sa) |

```bash
python scripts/run_compare.py --pv-share 0     # duyarlılık: güneş yok
```

**Bu sayıları rapora yazmadan önce:**

1. **Güneş payı varsayım.** Gerçek değer binanın gündüz yüküne bağlı ve elimizde bu bilgi yok. Raporda güneşsiz senaryo ana sonuç, güneşli senaryolar ek kazanç olarak verilmeli.
2. **Pompa 2–3 kat daha sık başlıyor.** MPC başlatma sayısını cezalandırmıyor, bu da pompanın aşınmasını artırır. Çözüm tamsayılı programlama (MILP) ya da asgari çalışma süresi kısıtı. Wilo'nun jürisi bunu kesin sorar.
3. **Deprem senaryosundaki ödünleşim güneşe bağlı.** Güneş varken AquaVault depoyu düşük tutuyor, gündüz güneşle dolduracağını biliyor. Kesinti anında deposunda 30,3 m³ su var, klasik işletmede 54,8 m³. Güneş yokken depoyu gece tarifesinde dolduruyor ve kesinti anında **72,9 m³** tutuyor, klasik işletmeden fazla. İki durumda da 72 saatlik rezerv garantisi sağlanıyor. Bir "afet riski yüksek" modu rezerv tabanını yükseltebilir.
4. **Tatilde klor ihlali ikisinde de sürüyor.** Su az kullanılınca pompalama tek başına yetmiyor, klor dozlama ya da sirkülasyon gerekiyor. Sistem bunu uyarı olarak veriyor, kendisi çözemiyor.
5. **Klor parametreleri doğrulanmadı.** k20 ve θ değerleri varsayım, ihlal saatleri bu yüzden yalnızca gösterim amaçlı.

## Neyin gerçek, neyin varsayım olduğu

| Girdi | Durum |
|---|---|
| İstanbul saatlik sıcaklık, yağış, güneş ışınımı (2025) | **Gerçek**: Open-Meteo arşivi. Hackathonda mükemmel tahmin olarak kullanılıyor. |
| Üç zamanlı tarife 2,94 / 4,38 / 6,17 TL/kWh | **Gerçek\***: EPDK 4 Nisan 2026, ikincil kaynaktan, muhtemelen KDV hariç. |
| Kişi başı 190 L/gün | **Ölçek**: İSKİ eski genel müdürü, haber. Tarihi belirsiz. |
| Depo devri < 3–5 gün (max_age 72 sa) | **Standart**: EPA depo değerlendirme protokolü. ABD şebeke deposu için yazılmış. |
| Rezerv: 15 L/kişi/gün × 3 gün | Sphere standardı (doğrulanmadı) ve 72 saat hedefi (AFAD metni doğrulanmadı). |
| Günlük desen, sıcaklık katsayısı, gürültü | **Varsayım** (`demand.py`). |
| Pompa basma yüksekliği ve verimi, depo boyutu, PV, PV'nin pompaya payı (%30) | **Varsayım** (`config.py`). |
| Klor bozunma parametreleri | **Varsayım**, literatürden doğrulanmalı. |

Saatlik konut tüketim verisi bulunamadı. Aalborg verisi kısıtlı erişimli ve müstakil evlere ait, Tethys konut dışı ve henüz yayımlanmadı. Talep verisi bu yüzden yarı sentetik ve raporda öyle yazılmalı.

## Bilinçli olarak dışarıda bırakılanlar

- **"Yağmurdan önce depoyu boşalt, taşkın tamponu aç."** İçme suyu deposu yağmur suyu almaz. Yağmur gelince depo yağmurla dolmaz, boşaltılan arıtılmış su da boşa gider. AquaVault metninin kendisi de "içme suyunu sırf tazelemek için boşaltmak temel strateji olmamalı" diyor. Taşkın tamponu fikri ancak **ayrı bir yağmur suyu deposu** varsa anlamlı. Ayrı bir modül olarak eklenebilir: yağış tahmini düşünce yağmur deposunu sulama ya da rezervuar suyu için önceden kullanmak. Yağış verisi bu yüzden kayıtta duruyor ama karar vermede kullanılmıyor.
- **Sıcak su hattı ve 50–55 °C sirkülasyonu.** Bu ayrı bir sistem (lejyonella yönetimi). Kapsamı büyütür, MVP'de yok.
- **Komşu depoların koordinasyonu / şehir katmanı.** 5 Aralık hedefi: N bina deposunu WNTR ile bir şebekeye bağlamak.

## Yol haritası

**Salı'ya (rapor + video):**
- [x] Depo dijital ikizi, güvenlik duvarı, MPC, klasik kontrolcü, dört senaryo
- [x] PV varsayımını düzeltmek: `pv_pump_share` parametresi ve %0 / %30 / %100 duyarlılık analizi
- [ ] Bina tesisat tipini mentörle doğrulamak (pompayla dolan depo mu, flotörle dolan depo mu)
- [ ] Rapor: problem → mimari → ilk sonuçlar (sınırlarıyla birlikte) → 5 Aralık planı

**5 Aralık'a:**
- [ ] Pompa başlatma cezası ya da asgari çalışma süresi (MILP)
- [ ] LightGBM tahminci, basit tahminle karşılaştırma
- [ ] Dayanıklılık deneyi: bozulmuş tahminle maliyet ve rezerv nasıl değişiyor
- [ ] Su Tazelik Skoru (0–100): su yaşı / 72 sa ve klor / alt sınırdan türetilecek, keyfi eşik olmayacak
- [ ] FastAPI (`/simulate?scenario=...`, `LOG_COLUMNS` formatında JSON)
- [ ] Dashboard: seviye, rezerv çizgisi, su yaşı, fiyat bantları, karar gerekçeleri, deprem butonu
- [ ] Afet riski modu (rezerv tabanını yükseltir), WNTR ile şehir katmanı

## Ekip iş bölümü önerisi

- **AI:** `forecast.py`, `controllers.py`, deneyler.
- **Backend:** `simulate.py` çevresine FastAPI, senaryo uç noktaları.
- **Frontend:** `outputs/*.csv` dosyalarıyla dashboard. Kolonlar `LOG_COLUMNS` içinde sabit, backend'i beklemeden başlanabilir.
