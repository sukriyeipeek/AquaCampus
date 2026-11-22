"""Katman 1: kural tabanli guvenlik duvari. AI/MPC ne onerirse onersin son soz burada.

Sira onemli: (1) veri/sebeke durumu, (2) fiziksel sinirlar, (3) rezerv tabani, (4) kalite uyarilari.
"""

from dataclasses import dataclass

from .config import SystemConfig
from .tank import TankState


@dataclass(frozen=True)
class SafetyDecision:
    pump_m3: float
    mode: str               # "normal" | "guvenli-mod" | "afet"
    overrides: tuple        # hangi kuralin devreye girdigi
    alerts: tuple           # operatore uyarilar


def enforce(cmd_m3: float, s: TankState, cfg: SystemConfig, expected_demand_m3: float,
            mains_ok: bool = True, data_ok: bool = True, fallback_m3: float = 0.0) -> SafetyDecision:
    overrides, alerts = [], []
    mode = "normal"

    if not mains_ok:
        # Sebeke suyu yok: pompalanacak su yok, rezerv yalnizca kritik kullanima.
        return SafetyDecision(0.0, "afet", ("sebeke-yok",),
                              ("AFET MODU: dis su girisi yok, rezerv kritik kullanima ayrildi",))

    if not data_ok:
        cmd_m3, mode = fallback_m3, "guvenli-mod"
        overrides.append("veri-yok -> klasik seviye kontrolu")

    # Fiziksel sinirlar
    cmd = min(max(cmd_m3, 0.0), cfg.pump.max_m3_per_h)
    headroom = cfg.tank.capacity_m3 - s.volume_m3 + expected_demand_m3
    if cmd > headroom:
        cmd = max(headroom, 0.0)
        overrides.append("tasma-onleme")

    # Rezerv tabani: bu saatin sonunda hacim rezervin altina inmemeli
    reserve = cfg.building.reserve_m3
    projected = s.volume_m3 + cmd - expected_demand_m3
    if projected < reserve:
        need = min(reserve - projected + cmd, cfg.pump.max_m3_per_h)
        if need > cmd:
            cmd = need
            overrides.append("rezerv-tabani")

    # Kalite: pompalama ile cozulemeyebilir, o yuzden uyari
    if s.chlorine_mg_l < cfg.quality.min_chlorine_mg_l:
        alerts.append(f"klor {s.chlorine_mg_l:.2f} mg/L < {cfg.quality.min_chlorine_mg_l}: "
                      "klor olcumu / dozlama kontrolu onerilir")
    if s.age_h > cfg.quality.max_age_h:
        alerts.append(f"su yasi {s.age_h:.0f} sa > {cfg.quality.max_age_h:.0f} sa: devir artirilmali")

    return SafetyDecision(cmd, mode, tuple(overrides), tuple(alerts))


def explain(safe: SafetyDecision, proposed_m3: float, proposed_reason: str) -> str:
    """Kayittaki gerekce: guvenlik karari degistirdiyse onu yaz, yoksa kontrolcunun gerekcesini."""
    if safe.mode == "afet":
        return "afet modu: sebeke suyu yok, pompa durduruldu, rezerv kritik kullanimda"
    parts = []
    if safe.mode == "guvenli-mod":
        parts.append("guvenli mod: tahmin verisi yok, klasik seviye kontrolune gecildi")
    if "tasma-onleme" in safe.overrides:
        parts.append(f"tasma onleme: pompa {proposed_m3:.1f} -> {safe.pump_m3:.1f} m3")
    if "rezerv-tabani" in safe.overrides:
        parts.append(f"rezerv tabani: pompa {proposed_m3:.1f} -> {safe.pump_m3:.1f} m3")
    if not parts:
        return proposed_reason
    return "; ".join(parts) + f" (kontrolcu onerisi: {proposed_reason})"
