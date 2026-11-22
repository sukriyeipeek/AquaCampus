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
| `aquavault/demand.py` | Talep: gerçek (BDG2) ya da varsayımsal ritim × İstanbul ölçeği × sıcaklık × doluluk. |
| `aquavault/bdg2.py` | Gerçek kampüs desenini yükler, dönem etkisini temizler, hedef yıla taşır. |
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
python scripts/run_compare.py --demand sentetik   # varsayımsal talep deseni (varsayılan: bdg2)
python scripts/run_compare.py --pv-share 0        # güneş paneli yok
```

## Sonuçlar (22 Kasım 2026, 400 kişi, 100 m³ depo, bir hafta)

Talep deseni artık **gerçek kampüs verisinden** geliyor: ABD'deki bir üniversitenin 29 yurt binası, saatlik
(BDG2, bkz. `data/external/bdg2/KAYNAK.md`). Saat içi ve haftalık ritim gerçek. Günlük seviye ise İstanbul
ölçeğinden (190 L/kişi/gün), İstanbul sıcaklığından ve bizim doluluk takvimimizden geliyor.

**Ana sonuç: güneş paneli yok.** Tasarrufun tek kaynağı pompalamayı ucuz saatlere kaydırmak.

| Senaryo | Maliyet TL (klasik → AquaVault) | Puant kWh | Yaş aşımı sa | Pompa başlatma |
|---|---|---|---|---|
| Normal (Nisan) | 457,9 → 338,1 (−26%) | 0 → 0 | 0 → 0 | 7 → 14 |
| Sıcak hava (21 Tem) | 658,9 → 381,6 (−42%) | 55,6 → 0 | 0 → 0 | 8 → 12 |
| Tatil (%20 doluluk) | 114,6 → 62,4 (−46%) | 0 → 0,5 | 47 → 7 | 2 → 14 |
| Deprem (72 sa şebeke yok) | 284,2 → 200,6 (−29%) | 6,5 → 0,5 | 24 → 24 | 5 → 12 |

Normal haftada m³ başına pompalama maliyeti: **0,88 → 0,64 TL/m³**. Hiçbir senaryoda rezerv delinmedi, karşılanmayan talep olmadı.

**Varsayımsal desenle fark.** Eski sentetik desende klasik işletme puant saatlerinde neredeyse hiç pompalamıyordu.
Gerçek desende sıcak haftada puant saatlerinde 55,6 kWh harcıyor. Gerçek tüketim akşam ve gece yarısına kadar
yüksek seyrettiği için depo puant saatlerinde alt eşiğe düşüyor. Tasarruf oranı değişti (sentetik %32–43, gerçek %26–46),
ama işaret değişmedi. Karşılaştırmak için: `python scripts/run_compare.py --demand sentetik --pv-share 0`.

**Güneş panelli (pv_pump_share = %30, varsayılan):** normal 260,7 → 30,7 · sıcak 418,9 → 9,3 · tatil 18,1 → 0 · deprem 134,2 → 13,0 TL.
Bu tablo güneş payı varsayımına çok duyarlı. Raporda ek kazanç olarak verilmeli.

**Bu sayıları rapora yazmadan önce:**

1. **Talep deseni gerçek, seviye değil.** Ritim ABD'deki bir kampüsten geliyor, İstanbul'daki bir kampüsten değil. Kişi başı tüketim ve sıcaklık katsayısı hâlâ varsayım.
2. **Deprem ödünleşimi.** Güneş yokken kesinti anında depoda klasik işletmede 93,8 m³, AquaVault'ta 85,6 m³ su var. Güneş %30 iken bu fark 93,8'e 27,4 m³ olur. Hepsi 72 saatlik rezerv garantisinin üstünde, ama "AI daha fazla yedek tutar" denemez. Bir "afet riski yüksek" modu rezerv tabanını yükseltebilir.
3. **Pompa başlatma sayısı 2–3 kat artıyor**, ama üretici sınırlarının içinde kalıyor. Pompamız yaklaşık 3,3 kW. NEMA tablosu (ikincil kaynak) bu sınıf için saatte 6 başlatma veriyor, Franklin Electric günde 10'un altını öneriyor. AquaVault günde en fazla 4 başlatma yapıyor. Başlatma cezası yine de eklenecek.
4. **Tatilde klor ihlali ikisinde de sürüyor.** Pompalama tek başına yetmiyor, dozlama ya da sirkülasyon gerekiyor. Sistem bunu uyarı olarak veriyor.
5. **Klor parametreleri doğrulanmadı.** Formül literatürdeki standart forma uyuyor (k·θ^(T−20)), ama değerler varsayım.

## Neyin gerçek, neyin varsayım olduğu

| Girdi | Durum |
|---|---|
| İstanbul saatlik sıcaklık, yağış, güneş ışınımı (2025) | **Gerçek**: Open-Meteo arşivi. Hackathonda mükemmel tahmin olarak kullanılıyor. |
| Üç zamanlı tarife 2,94 / 4,38 / 6,17 TL/kWh | **Gerçek\***: EPDK 4 Nisan 2026, ikincil kaynaktan, muhtemelen KDV hariç. |
| Kişi başı 190 L/gün | **Ölçek**: İSKİ eski genel müdürü, haber. Tarihi belirsiz. |
| Depo devri < 3–5 gün (max_age 72 sa) | **Standart**: EPA depo değerlendirme protokolü. ABD şebeke deposu için yazılmış. |
| Rezerv: 15 L/kişi/gün × 3 gün | Sphere standardı (doğrulanmadı) ve 72 saat hedefi (AFAD metni doğrulanmadı). |
| Saatlik ve haftalık tüketim ritmi | **Gerçek**: BDG2, ABD'de bir kampüsün 29 yurt binası, 2016–17 (CC BY-SA 4.0). |
| Sıcaklık katsayısı (%1,5/°C), günlük seviye | **Varsayım** (`demand.py`). |
| Pompa basma yüksekliği ve verimi, depo boyutu, PV, PV'nin pompaya payı (%30) | **Varsayım** (`config.py`). |
| Klor bozunma parametreleri | **Varsayım**, literatürden doğrulanmalı. |

Türkiye'den saatlik bina tüketim verisi bulunamadı. Tethys veri setinin makalesi yayımlandı, ama bina türleri belirtilmemiş ve indirme adresi henüz yok. UNICON (La Trobe) aday, ama veriye henüz bakılmadı.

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
