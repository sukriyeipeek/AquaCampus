"""Gercek kampus su tuketimi deseni: Building Data Genome Project 2 (BDG2).

Kaynak ve lisans: data/external/bdg2/KAYNAK.md (CC BY-SA 4.0).

Ne aliyoruz, ne almiyoruz:
- ALIYORUZ: saat ici ve hafta ici/sonu ritmi, gercek dalgalanma (gurultu). Bir kampusteki
  birden fazla binanin ortalamasi; her bina once kendi ortalamasina bolunur ki buyuk bina baskin olmasin.
- ALMIYORUZ: gunluk seviye. Seri, 7 gunluk hareketli ortalamasina bolunur. Boylece ABD'deki
  donem/tatil takvimi ve ABD havasinin etkisi temizlenir; gunluk seviyeyi Istanbul olcegi,
  Istanbul sicakligi ve bizim doluluk takvimimiz belirler.
- Birim belgelenmemis (wiki "kWh" diyor, su icin anlamsiz). Desen birimden bagimsiz oldugu icin sorun degil.
- Zaman damgalarinin yerel saat oldugu varsayiliyor (en dusuk tuketim 05:00'te; UTC olsaydi gece yarisina duserdi).
"""

from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "external" / "bdg2"


def load_buildings(site: str = "Panther", usage: str = "Residence", min_coverage: float = 0.9,
                   data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Secilen kampus ve kullanim turundeki binalarin saatlik su serileri (veri dolulugu esiginin ustundekiler)."""
    water = pd.read_csv(data_dir / "water_cleaned.csv", parse_dates=["timestamp"], index_col="timestamp")
    meta = pd.read_csv(data_dir / "metadata.csv").set_index("building_id").reindex(water.columns)
    pick = ((meta["site_id"] == site)
            & meta["sub_primaryspaceusage"].str.contains(usage, case=False, na=False)
            & (water.notna().mean() >= min_coverage))
    cols = pick[pick].index
    if len(cols) == 0:
        raise ValueError(f"{site}/{usage} icin uygun bina yok")
    return water[cols]


def campus_shape(buildings: pd.DataFrame) -> pd.Series:
    """Ortalamasi ~1 olan saatlik desen: saat ici ve haftalik ritim, gunluk seviye haric."""
    b = buildings.where(buildings >= 0)                # negatif okuma = sayac hatasi
    rel = (b / b.mean()).mean(axis=1, skipna=True)     # binalar arasi ortalama, eksik binalar atlanir
    rel = rel.interpolate(limit=6).ffill().bfill()     # kisa bosluklari doldur
    level = rel.rolling(168, center=True, min_periods=72).mean()
    shape = (rel / level).clip(lower=0)
    return (shape / shape.mean()).rename("bdg2_shape")


def map_to_index(shape: pd.Series, target: pd.DatetimeIndex) -> np.ndarray:
    """Deseni hedef yila tasir. Kaydirma tam hafta sayisidir, yani carsamba yine carsambaya duser."""
    weeks = round((target[0].normalize() - shape.index[0].normalize()).days / 7)
    src = target - pd.Timedelta(weeks=weeks)
    year = pd.Timedelta(weeks=52)
    while src.max() > shape.index[-1]:
        src = src.where(src <= shape.index[-1], src - year)
    while src.min() < shape.index[0]:
        src = src.where(src >= shape.index[0], src + year)
    return shape.reindex(src).interpolate().to_numpy()


def semester_levels(buildings: pd.DataFrame) -> pd.Series:
    """Rapor icin: aylik tuketim seviyesi (yillik ortalama = 1). Donem ve tatil etkisini gosterir."""
    b = buildings.where(buildings >= 0)
    rel = (b / b.mean()).mean(axis=1, skipna=True)
    return (rel.groupby(rel.index.month).mean() / rel.mean()).round(2).rename("ay_seviyesi")
