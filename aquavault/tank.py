"""Depo dijital ikizi: hacim, su yasi ve serbest klor, saatlik adimla.

Model: tam karisimli depo (CSTR). Giren taze su icerdekiyle aninda karisir.
Gercek depolarda katmanlasma olabilir; bu basitlestirme bir VARSAYIMdir.
"""

from dataclasses import dataclass, replace
import math

from .config import WaterQuality


@dataclass(frozen=True)
class TankState:
    volume_m3: float
    age_h: float
    chlorine_mg_l: float


@dataclass(frozen=True)
class StepResult:
    state: TankState
    served_m3: float
    unmet_m3: float


def step(s: TankState, inflow_m3: float, demand_m3: float, temp_c: float,
         q: WaterQuality, capacity_m3: float, dt_h: float = 1.0) -> StepResult:
    # 1) Talep once mevcut sudan, yetmezse ayni saat giren sudan karsilanir.
    served = min(demand_m3, s.volume_m3 + inflow_m3)
    from_old = min(served, s.volume_m3)
    from_new = served - from_old

    old_left = s.volume_m3 - from_old
    new_left = inflow_m3 - from_new
    volume = min(old_left + new_left, capacity_m3)   # guvenlik katmani tasmayi zaten engeller

    # 2) Su yasi: kalan eski su dt kadar yaslanir, yeni su ortalama dt/2 yasindadir.
    if volume <= 1e-9:
        return StepResult(TankState(0.0, 0.0, q.inflow_chlorine_mg_l), served, demand_m3 - served)
    age = (old_left * (s.age_h + dt_h) + new_left * dt_h / 2) / (old_left + new_left)

    # 3) Klor: birinci derece bozunma, hizi sicaklikla artar (VARSAYIM parametreler).
    k = q.k20_per_h * q.theta ** (temp_c - 20)
    cl = (old_left * s.chlorine_mg_l * math.exp(-k * dt_h)
          + new_left * q.inflow_chlorine_mg_l * math.exp(-k * dt_h / 2)) / (old_left + new_left)

    return StepResult(TankState(volume, age, cl), served, demand_m3 - served)


def tank_temperature(daily_air_temp_c: float) -> float:
    """VARSAYIM: depo suyu gunluk ortalama hava sicakligini izler, 8-28 C araliginda kalir."""
    return min(max(daily_air_temp_c, 8.0), 28.0)
