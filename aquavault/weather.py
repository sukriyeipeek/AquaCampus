"""Weather Intelligence veri katmani: Open-Meteo'dan saatlik sicaklik, yagis ve gunes isinimi.

Hackathon'da gecmis donem (archive) 'mukemmel hava tahmini' olarak kullanilir.
Canli sistemde ayni alanlar forecast API'sinden gelir (bkz. FORECAST_URL).
Ag yoksa sentetik yedek uretilir ve kaynagi 'synthetic' diye isaretlenir.
"""

import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"   # canli surum icin
VARIABLES = ["temperature_2m", "precipitation", "shortwave_radiation"]


def load_weather(start: str, end: str, lat: float, lon: float,
                 cache_dir: Path, offline: bool = False) -> tuple[pd.DataFrame, str]:
    """Saatlik hava verisi (temperature_c, precip_mm, ghi_w_m2) ve kaynak etiketi."""
    index = pd.date_range(start, f"{end} 23:00", freq="h")
    cache = Path(cache_dir) / f"weather_{lat}_{lon}_{start}_{end}.csv"

    if cache.exists():
        return pd.read_csv(cache, index_col=0, parse_dates=True).reindex(index), "open-meteo"

    if not offline:
        url = (f"{ARCHIVE_URL}?latitude={lat}&longitude={lon}&start_date={start}&end_date={end}"
               f"&hourly={','.join(VARIABLES)}&timezone=Europe%2FIstanbul")
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                h = json.load(r)["hourly"]
            df = pd.DataFrame({
                "temperature_c": h["temperature_2m"],
                "precip_mm": h["precipitation"],
                "ghi_w_m2": h["shortwave_radiation"],
            }, index=pd.to_datetime(h["time"]), dtype=float)
            df = df.reindex(index).interpolate(limit_direction="both")
            cache.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(cache)
            return df, "open-meteo"
        except Exception as e:
            print(f"[uyari] Open-Meteo alinamadi ({e}); sentetik havaya geciliyor.")

    doy = index.dayofyear.to_numpy()
    hr = index.hour.to_numpy()
    temp = 15 - 9 * np.cos(2 * np.pi * (doy - 20) / 365) + 4 * np.sin(2 * np.pi * (hr - 9) / 24)
    sun = np.clip(np.sin(np.pi * (hr - 6) / 13), 0, None) * (550 + 300 * -np.cos(2 * np.pi * (doy - 20) / 365))
    return pd.DataFrame({"temperature_c": temp, "precip_mm": 0.0, "ghi_w_m2": sun}, index=index), "synthetic"


def pv_output_kwh(ghi_w_m2: pd.Series, kwp: float, performance_ratio: float) -> pd.Series:
    """Basit PV modeli: saatlik uretim (kWh) = kWp * (isinim / 1000 W/m2) * performans orani.
    Panel egimi ve yonu ihmal edildi (VARSAYIM)."""
    return (kwp * ghi_w_m2.clip(lower=0) / 1000 * performance_ratio).rename("pv_kwh")
