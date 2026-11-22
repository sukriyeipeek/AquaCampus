"""Dort senaryoda klasik isletme ile AquaVault'u karsilastirir.

  python scripts/run_compare.py               # tum senaryolar
  python scripts/run_compare.py --scenario sicak_hava --offline
Ciktilar: outputs/<senaryo>_<kontrolcu>.csv ve outputs/ozet.csv
"""

import argparse
from dataclasses import replace
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aquavault import bdg2                                       # noqa: E402
from aquavault.config import SystemConfig                       # noqa: E402
from aquavault.controllers import BaselineController, MPCController  # noqa: E402
from aquavault.demand import PROFILES, make_demand              # noqa: E402
from aquavault.forecast import WeatherAwareNaive                # noqa: E402
from aquavault.metrics import compare                           # noqa: E402
from aquavault.simulate import run                              # noqa: E402
from aquavault.weather import load_weather, pv_output_kwh       # noqa: E402

YEAR_START, YEAR_END = "2025-01-01", "2025-12-31"
WEEK = 7 * 24


def hottest_week_start(weather: pd.DataFrame) -> str:
    daily = weather["temperature_c"].resample("D").mean()
    roll = daily.rolling(7).mean().loc["2025-01-15":]
    return str((roll.idxmax() - pd.Timedelta(days=6)).date())


def scenarios(weather):
    """Her senaryo: baslangic, doluluk degisikligi, sebeke kesintisi."""
    idx = weather.index
    hot = hottest_week_start(weather)
    holiday = pd.Series(1.0, index=idx)
    holiday.loc["2025-08-04":"2025-08-10 23:00"] = 0.2          # kampus tatili: %20 doluluk
    mains = pd.Series(True, index=idx)
    mains.loc["2025-04-16 08:00":"2025-04-19 07:00"] = False     # 72 saat sebeke yok (deprem)
    return {
        "normal": dict(start="2025-04-07", occupancy=None, mains=None),
        "sicak_hava": dict(start=hot, occupancy=None, mains=None),
        "tatil": dict(start="2025-08-04", occupancy=holiday, mains=None),
        "deprem": dict(start="2025-04-14", occupancy=None, mains=mains),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="all")
    ap.add_argument("--profile", choices=PROFILES, default="base")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--demand", choices=["bdg2", "sentetik"], default="bdg2",
                    help="talep deseni: gercek kampus yurtlari (BDG2) ya da varsayimsal desen")
    ap.add_argument("--pv-share", type=float, default=None,
                    help="PV uretiminin pompaya ayrilan payi (0-1), varsayilan config'teki deger")
    a = ap.parse_args()

    cfg = SystemConfig()
    if a.pv_share is not None:
        cfg = replace(cfg, building=replace(cfg.building, pv_pump_share=a.pv_share))
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    weather, src = load_weather(YEAR_START, YEAR_END, cfg.lat, cfg.lon, ROOT / "data" / "cache", a.offline)
    pv = cfg.building.pv_pump_share * pv_output_kwh(weather["ghi_w_m2"], cfg.building.pv_kwp,
                                                    cfg.building.pv_performance_ratio)
    profile = PROFILES[a.profile]
    real_shape = None
    if a.demand == "bdg2":
        real_shape = bdg2.map_to_index(bdg2.campus_shape(bdg2.load_buildings()), weather.index)
    critical = cfg.building.n_people * cfg.building.critical_l_per_person_day / 1000 / 24

    print(f"hava kaynagi: {src} | rezerv: {cfg.building.reserve_m3:.1f} m3 | "
          f"pompa: {cfg.pump.kwh_per_m3:.3f} kWh/m3 | profil: {a.profile} | "
          f"PV'nin pompaya payi: {cfg.building.pv_pump_share:.0%} | talep deseni: {a.demand}")

    summary = []
    for name, sc in scenarios(weather).items():
        if a.scenario not in ("all", name):
            continue
        demand = make_demand(weather, cfg.building.n_people, cfg.building.liters_per_person_day,
                             profile, occupancy=sc["occupancy"], real_shape=real_shape)
        logs = {}
        for ctrl in (BaselineController(cfg), MPCController(cfg)):
            lg = run(ctrl, WeatherAwareNaive(profile), cfg, weather, demand, pv, sc["start"], WEEK,
                     mains_ok=sc["mains"], critical_demand_m3_h=critical, occupancy=sc["occupancy"])
            lg.to_csv(out / f"{name}_{ctrl.name}.csv", index=False)
            logs[ctrl.name] = lg
        table = compare(logs, cfg)
        print(f"\n=== {name} (baslangic {sc['start']}) ===")
        print(table.to_string())
        if sc["mains"] is not None:
            for cname, lg in logs.items():
                cut = lg.loc[lg["mode"] == "afet"]
                v = cut["volume_m3"].iloc[0] + cut["demand_m3"].iloc[0] if len(cut) else float("nan")
                print(f"  {cname}: kesinti aninda {v:.1f} m3 -> kritik tuketimle ~{v / critical:.0f} saat dayanir")
        summary.append(table.T.assign(senaryo=name))
    if summary:
        pd.concat(summary).to_csv(out / "ozet.csv")


if __name__ == "__main__":
    main()
