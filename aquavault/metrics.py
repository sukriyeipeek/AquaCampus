"""Basari metrikleri: klasik vs AquaVault ayni tabloda."""

import pandas as pd

from .config import SystemConfig


def summarize(log: pd.DataFrame, cfg: SystemConfig) -> dict:
    pump_on = log["pump_m3"] > 0.1
    return {
        "maliyet_tl": round(log["cost_tl"].sum(), 1),
        "pompa_kwh": round(log["energy_kwh"].sum(), 1),
        "sebeke_kwh": round(log["grid_kwh"].sum(), 1),
        "puant_kwh": round(log.loc[log["tariff_period"] == "puant", "grid_kwh"].sum(), 1),
        "gunes_payi_%": round(100 * log["pv_used_kwh"].sum() / max(log["energy_kwh"].sum(), 1e-9), 1),
        "ort_su_yasi_sa": round(log["age_h"].mean(), 1),
        "yas_asim_saat": int((log["age_h"] > cfg.quality.max_age_h).sum()),
        "klor_ihlal_saat": int((log["chlorine_mg_l"] < cfg.quality.min_chlorine_mg_l).sum()),
        # Afet modunda rezervin kullanilmasi amactir, ihlal sayilmaz.
        "rezerv_ihlal_saat": int(((log["volume_m3"] < cfg.building.reserve_m3 - 1e-6)
                                  & (log["mode"] != "afet")).sum()),
        "karsilanmayan_m3": round(log["unmet_m3"].sum(), 2),
        "pompa_baslatma": int((pump_on & ~pump_on.shift(fill_value=False)).sum()),
        "ort_hacim_m3": round(log["volume_m3"].mean(), 1),
    }


def compare(logs: dict[str, pd.DataFrame], cfg: SystemConfig) -> pd.DataFrame:
    return pd.DataFrame({name: summarize(lg, cfg) for name, lg in logs.items()})
