"""Tum parametreler tek yerde. Her deger etiketli:
GERCEK  = olculmus/yayimlanmis veri,  OLCEK = haber/ikincil kaynak,
STANDART = kilavuz degeri,  VARSAYIM = dogrulanmamis secim (rapordan once kontrol edilmeli).
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Building:
    n_people: int = 400                    # VARSAYIM: orta buyuklukte site / kampus binasi
    liters_per_person_day: float = 190     # OLCEK: ISKI eski genel muduru, 190 L/kisi/gun (tarihsiz)
    pv_kwp: float = 20.0                   # VARSAYIM: catida 20 kWp gunes paneli (0 = panel yok)
    pv_performance_ratio: float = 0.80     # VARSAYIM: inverter + sicaklik + kirlilik kayiplari
    pv_pump_share: float = 0.30            # VARSAYIM: PV uretiminin pompaya kalan payi; geri kalani
                                           # binanin gunduz yuklerine (asansor, aydinlatma) gider. 1.0 = hepsi pompaya
    critical_l_per_person_day: float = 15  # STANDART (dogrulanmadi): Sphere asgari icme+yemek+hijyen
    reserve_days: float = 3.0              # VARSAYIM: ilk 72 saat hedefi (AFAD metni dogrulanmadi)

    @property
    def reserve_m3(self) -> float:
        return self.n_people * self.critical_l_per_person_day * self.reserve_days / 1000


@dataclass(frozen=True)
class Tank:
    capacity_m3: float = 100.0             # VARSAYIM
    initial_m3: float = 60.0
    initial_age_h: float = 24.0
    initial_chlorine_mg_l: float = 0.45


@dataclass(frozen=True)
class Pump:
    """Hedef bina tipi: suyu pompayla depoya basan sistem (or. yeralti -> cati deposu).
    Flotorle sebeke basinciyla dolan depoda pompa enerjisi kaydirilamaz; README'ye bak."""
    max_m3_per_h: float = 15.0             # VARSAYIM
    head_m: float = 40.0                   # VARSAYIM: basma yuksekligi
    efficiency: float = 0.50               # VARSAYIM: pompa + motor toplam verim

    @property
    def kwh_per_m3(self) -> float:
        # E = rho * g * h / verim ; J/m3 -> kWh/m3
        return 1000 * 9.81 * self.head_m / self.efficiency / 3.6e6


@dataclass(frozen=True)
class WaterQuality:
    inflow_chlorine_mg_l: float = 0.50     # VARSAYIM: sebekeden gelen serbest klor
    min_chlorine_mg_l: float = 0.20        # VARSAYIM: alt sinir (mevzuat degeri dogrulanmadi)
    k20_per_h: float = 0.02                # VARSAYIM: 20 C'de birinci derece klor bozunma hizi
    theta: float = 1.07                    # VARSAYIM: sicaklik katsayisi, k(T) = k20 * theta^(T-20)
    max_age_h: float = 72.0                # STANDART: EPA depo devir hedefi < 3-5 gun; temkinli ucu


@dataclass(frozen=True)
class Tariff:
    """GERCEK*: EPDK 4 Nisan 2026 uc zamanli mesken tarifesi (ikincil kaynak, muhtemelen KDV haric)."""
    gece: float = 2.94      # 22:00-06:00
    gunduz: float = 4.38    # 06:00-17:00
    puant: float = 6.17     # 17:00-22:00

    def period(self, hour: int) -> str:
        if 6 <= hour < 17:
            return "gunduz"
        if 17 <= hour < 22:
            return "puant"
        return "gece"

    def price(self, hour: int) -> float:
        return getattr(self, self.period(hour))


@dataclass(frozen=True)
class MPCSettings:
    horizon_h: int = 24
    reserve_margin_frac: float = 0.10      # tahmin hatasina karsi, gunluk talebin %10'u kadar ek tampon
    pump_penalty_tl_per_m3: float = 0.01   # gereksiz pompalamayi caydiran kucuk ceza


@dataclass(frozen=True)
class SystemConfig:
    building: Building = field(default_factory=Building)
    tank: Tank = field(default_factory=Tank)
    pump: Pump = field(default_factory=Pump)
    quality: WaterQuality = field(default_factory=WaterQuality)
    tariff: Tariff = field(default_factory=Tariff)
    mpc: MPCSettings = field(default_factory=MPCSettings)
    lat: float = 41.01                     # Istanbul
    lon: float = 28.98
