"""Simulasyon dongusu: tahmin -> kontrolcu -> guvenlik -> depo. Tek kayit formati (frontend sozlesmesi)."""

import numpy as np
import pandas as pd

from .config import SystemConfig
from .safety import enforce, explain
from .tank import TankState, step, tank_temperature

# Frontend / backend arasindaki sozlesme: her saat icin bu kolonlar.
LOG_COLUMNS = ["timestamp", "controller", "mode", "volume_m3", "reserve_m3", "age_h", "chlorine_mg_l",
               "demand_m3", "demand_fc_m3", "served_m3", "unmet_m3", "proposed_pump_m3", "pump_m3", "energy_kwh",
               "pv_used_kwh", "grid_kwh", "price_tl_kwh", "tariff_period", "cost_tl",
               "temperature_c", "precip_mm", "reason", "overrides", "alerts"]


def run(controller, forecaster, cfg: SystemConfig, weather: pd.DataFrame, demand: pd.Series,
        pv_kwh: pd.Series, start: str, hours: int, mains_ok: pd.Series | None = None,
        critical_demand_m3_h: float | None = None, occupancy: pd.Series | None = None) -> pd.DataFrame:
    idx = weather.index
    t0 = idx.get_loc(pd.Timestamp(start))
    H = cfg.mpc.horizon_h
    price_all = np.array([cfg.tariff.price(h) for h in idx.hour])
    daily_temp = weather["temperature_c"].groupby(idx.date).transform("mean")

    s = TankState(cfg.tank.initial_m3, cfg.tank.initial_age_h, cfg.tank.initial_chlorine_mg_l)
    rows = []
    for t in range(t0, t0 + hours):
        ts = idx[t]
        ok = True if mains_ok is None else bool(mains_ok.get(ts, True))
        actual = demand.iloc[t]
        if not ok and critical_demand_m3_h is not None:
            actual = critical_demand_m3_h        # afet modunda tuketim kritik ihtiyaca indirilir

        fc = forecaster.predict(demand.iloc[:t], H,
                                past_temp=weather["temperature_c"].iloc[:t],
                                future_temp=weather["temperature_c"].iloc[t:t + H],
                                past_occ=None if occupancy is None else occupancy.iloc[:t],
                                future_occ=None if occupancy is None else occupancy.iloc[t:t + H])
        dec = controller.decide(s, demand_fc=fc, price=price_all[t:t + H],
                                pv_kwh=pv_kwh.iloc[t:t + H].to_numpy(),
                                temp_fc=weather["temperature_c"].iloc[t:t + H].to_numpy())
        safe = enforce(dec.pump_m3, s, cfg, expected_demand_m3=fc[0], mains_ok=ok)

        energy = safe.pump_m3 * cfg.pump.kwh_per_m3
        pv_used = min(energy, pv_kwh.iloc[t])
        grid = energy - pv_used
        r = step(s, safe.pump_m3, actual, tank_temperature(daily_temp.iloc[t]),
                 cfg.quality, cfg.tank.capacity_m3)

        rows.append({
            "timestamp": ts, "controller": controller.name, "mode": safe.mode,
            "volume_m3": r.state.volume_m3, "reserve_m3": cfg.building.reserve_m3,
            "age_h": r.state.age_h, "chlorine_mg_l": r.state.chlorine_mg_l,
            "demand_m3": actual, "demand_fc_m3": fc[0], "served_m3": r.served_m3, "unmet_m3": r.unmet_m3,
            "proposed_pump_m3": dec.pump_m3,
            "pump_m3": safe.pump_m3, "energy_kwh": energy, "pv_used_kwh": pv_used, "grid_kwh": grid,
            "price_tl_kwh": price_all[t], "tariff_period": cfg.tariff.period(ts.hour),
            "cost_tl": grid * price_all[t], "temperature_c": weather["temperature_c"].iloc[t],
            "precip_mm": weather["precip_mm"].iloc[t], "reason": explain(safe, dec.pump_m3, dec.reason),
            "overrides": "|".join(safe.overrides), "alerts": "|".join(safe.alerts),
        })
        s = r.state
    return pd.DataFrame(rows, columns=LOG_COLUMNS)
