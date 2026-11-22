"""Yari sentetik su talebi: gercek sicaklik + Istanbul olcegi + varsayimsal gunluk desen.
Ayrintili anlatim: ilk surum Projects/aquavault/data_gen/generate_demand.py ile ayni mantik.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DemandProfile:
    night_base: float = 0.35
    morning_peak_h: float = 7.5
    morning_amp: float = 1.0
    morning_width_h: float = 1.5
    evening_peak_h: float = 20.5
    evening_amp: float = 0.9
    evening_width_h: float = 2.0
    weekend_factor: float = 1.08
    weekend_shift_h: float = 1.5
    temp_ref_c: float = 20.0
    temp_coef_per_c: float = 0.015         # VARSAYIM: 20 C ustu her derece icin %1,5
    noise_sigma: float = 0.08
    noise_rho: float = 0.7


PROFILES = {
    "base": DemandProfile(),
    "hot_summer": DemandProfile(temp_coef_per_c=0.035),
    "late_evening": DemandProfile(morning_peak_h=8.5, evening_peak_h=22.0),
}


def _circular_gauss(h, center, width):
    d = np.abs(h - center)
    d = np.minimum(d, 24 - d)
    return np.exp(-0.5 * (d / width) ** 2)


def diurnal_shape(hour, p: DemandProfile, weekend: bool):
    shift = p.weekend_shift_h if weekend else 0.0
    def raw(h):
        return (p.night_base
                + p.morning_amp * _circular_gauss(h, p.morning_peak_h + shift, p.morning_width_h)
                + p.evening_amp * _circular_gauss(h, p.evening_peak_h, p.evening_width_h))
    return raw(np.asarray(hour) + 0.5) / raw(np.arange(24) + 0.5).mean()


def heat_factor(daily_temp_c, p: DemandProfile):
    """Weather Intelligence'in talebe etkisi; tahmin katmani da ayni fonksiyonu kullanir."""
    return 1 + p.temp_coef_per_c * np.clip(np.asarray(daily_temp_c) - p.temp_ref_c, 0, None)


def ar1_noise(n, sigma, rho, rng):
    eps = rng.normal(0, sigma * np.sqrt(1 - rho**2), n)
    x = np.empty(n)
    x[0] = rng.normal(0, sigma)
    for t in range(1, n):
        x[t] = rho * x[t - 1] + eps[t]
    return np.exp(x - sigma**2 / 2)


def make_demand(weather: pd.DataFrame, n_people: int, liters_per_person_day: float,
                profile: DemandProfile, occupancy: pd.Series | None = None, seed: int = 42,
                real_shape: np.ndarray | None = None) -> pd.Series:
    """Saatlik 'gercek' talep (m3). occupancy: 0-1 arasi doluluk carpani (tatil senaryosu icin).

    real_shape verilirse (bdg2.map_to_index ciktisi) varsayimsal gunluk desen, hafta sonu katsayisi
    ve sentetik gurultu yerine gercek kampus deseni kullanilir. Olcek, sicaklik ve doluluk ayni kalir.
    """
    idx = weather.index
    mean_m3_h = n_people * liters_per_person_day / 1000 / 24
    daily_temp = weather["temperature_c"].groupby(idx.date).transform("mean").to_numpy()
    occ = np.ones(len(idx)) if occupancy is None else occupancy.reindex(idx).fillna(1.0).to_numpy()

    if real_shape is not None:
        rhythm = np.asarray(real_shape)
    else:
        rng = np.random.default_rng(seed)
        hour = idx.hour.to_numpy()
        weekend = np.asarray(idx.dayofweek >= 5)
        shape = np.where(weekend, diurnal_shape(hour, profile, True), diurnal_shape(hour, profile, False))
        week = np.where(weekend, profile.weekend_factor, 1.0)
        rhythm = shape * week * ar1_noise(len(idx), profile.noise_sigma, profile.noise_rho, rng)

    return pd.Series(mean_m3_h * rhythm * heat_factor(daily_temp, profile) * occ,
                     index=idx, name="demand_m3")
