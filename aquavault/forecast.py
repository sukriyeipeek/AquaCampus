"""Katman 2: tahmin. Iki temel cizgi var; LightGBM sonraki adim.

- SeasonalNaive: 'gecen haftanin ayni saati'. Havayi bilmez.
- WeatherAwareNaive: ayni tahmin, ama yarinin sicaklik tahminine gore olceklenir.
  Weather Intelligence'in katkisi bu ikisinin farki olarak olculur.

TODO (5 Aralik): LightGBMForecaster ayni arayuzle (predict) eklenecek;
girdiler saat, gun, gecmis talep gecikmeleri, sicaklik tahmini, doluluk.
"""

import numpy as np
import pandas as pd

from .demand import DemandProfile, heat_factor


class SeasonalNaive:
    def __init__(self, season_h: int = 168):
        self.season_h = season_h

    def predict(self, history: pd.Series, horizon_h: int, **_) -> np.ndarray:
        lag = self.season_h if len(history) >= self.season_h else 24
        base = history.iloc[-lag:].to_numpy()
        return np.resize(base, horizon_h)


class WeatherAwareNaive(SeasonalNaive):
    def __init__(self, profile: DemandProfile, season_h: int = 168):
        super().__init__(season_h)
        self.profile = profile

    def predict(self, history: pd.Series, horizon_h: int, *, past_temp: pd.Series = None,
                future_temp: pd.Series = None, past_occ: pd.Series = None,
                future_occ: pd.Series = None, **_) -> np.ndarray:
        base = super().predict(history, horizon_h)
        lag = self.season_h if len(history) >= self.season_h else 24
        if past_temp is not None and future_temp is not None:
            then = past_temp.iloc[-lag:].to_numpy()[:horizon_h]
            now = future_temp.to_numpy()[:horizon_h]
            # Gunluk ortalama yerine 24 saatlik ortalama: tahmin anindaki bilgiyle uyumlu
            base = base * (heat_factor(np.full_like(now, now.mean()), self.profile) /
                           heat_factor(np.full_like(then, then.mean()), self.profile))
        if past_occ is not None and future_occ is not None:
            # Doluluk takvimi (tatil, sinav haftasi) bilinen gelecek bilgisidir.
            then_o = np.resize(past_occ.iloc[-lag:].to_numpy(), horizon_h)
            base = base * future_occ.to_numpy()[:horizon_h] / np.maximum(then_o, 1e-3)
        return base
