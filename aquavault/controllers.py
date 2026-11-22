"""Kontrolculer: klasik isletme (baseline) ve Katman 3, MPC.

MPC her saat onumuzdeki H saat icin dogrusal program cozer, yalnizca ilk saati uygular
(receding horizon). Karar degiskeni: her saat basilan m3.
"""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog

from .config import SystemConfig
from .tank import TankState


@dataclass
class Decision:
    pump_m3: float
    reason: str


class BaselineController:
    """Bugunku sistem: seviye alt esige dusunce tam guc pompala, ust esikte dur (histerezis)."""
    name = "klasik"

    def __init__(self, cfg: SystemConfig, low_frac: float = 0.40, high_frac: float = 0.90):
        self.cfg, self.low, self.high = cfg, low_frac, high_frac
        self.on = False

    def decide(self, s: TankState, **_) -> Decision:
        cap = self.cfg.tank.capacity_m3
        if s.volume_m3 <= self.low * cap:
            self.on = True
        elif s.volume_m3 >= self.high * cap:
            self.on = False
        return Decision(self.cfg.pump.max_m3_per_h if self.on else 0.0,
                        "seviye esigi" if self.on else "depo yeterli")


class MPCController:
    name = "aquavault"

    def __init__(self, cfg: SystemConfig):
        self.cfg = cfg

    def decide(self, s: TankState, *, demand_fc: np.ndarray, price: np.ndarray,
               pv_kwh: np.ndarray, temp_fc: np.ndarray, **_) -> Decision:
        c = self.cfg
        H = len(demand_fc)
        k = c.pump.kwh_per_m3
        pmax = c.pump.max_m3_per_h
        V0 = s.volume_m3
        D = np.cumsum(demand_fc)                         # tahmini kumulatif tuketim
        L = np.tril(np.ones((H, H)))                     # V_t = V0 - D_t + (L p)_t

        v_min = c.building.reserve_m3 + c.mpc.reserve_margin_frac * demand_fc.mean() * 24
        # Su tazeligi icin hacim ust siniri: devir suresi = V / ortalama cikis <= max_age
        v_fresh = c.quality.max_age_h * demand_fc.mean()
        conflict = v_fresh < v_min
        v_fresh = max(v_fresh, v_min)
        v_fresh_t = np.maximum(v_fresh, V0 - D)          # dogal azalma disinda bosaltma yok
        target = v_min + 0.5 * (min(c.tank.capacity_m3, v_fresh) - v_min)

        # Degiskenler: [p(H), g(H), s_low(H), s_fresh(H), s_term(1)]
        n = 4 * H + 1
        P, G, SL, SF, ST = (slice(0, H), slice(H, 2 * H), slice(2 * H, 3 * H),
                            slice(3 * H, 4 * H), slice(4 * H, n))
        cost = np.zeros(n)
        cost[G] = price                                  # sebekeden alinan kWh * TL/kWh
        cost[P] = c.mpc.pump_penalty_tl_per_m3
        cost[SL] = 1000.0                                # rezerv tamponunu delmek cok pahali
        cost[SF] = 2.0                                   # tazelik sinirini asmak yumusak ceza
        cost[ST] = 1.5 * price.min() * k                 # ufuk sonunda depoyu tamamen bosaltma

        rows, rhs = [], []
        def add(block_coefs, b):
            row = np.zeros(n)
            for sl, coef in block_coefs:
                row[sl] = coef
            rows.append(row); rhs.append(b)

        for t in range(H):
            add([(P, L[t])], c.tank.capacity_m3 - V0 + D[t])          # kapasite (kesin)
            e = np.zeros(H); e[t] = 1
            add([(P, -L[t]), (SL, -e)], V0 - D[t] - v_min)            # rezerv + tampon
            add([(P, L[t]), (SF, -e)], v_fresh_t[t] - V0 + D[t])      # tazelik
            add([(P, k * e), (G, -e)], pv_kwh[t])                     # PV disi enerji sebekeden
        add([(P, -L[H - 1]), (ST, np.ones(1))], 0)                    # placeholder, asagida duzelt
        rows[-1][ST] = -1
        rhs[-1] = V0 - D[H - 1] - target

        bounds = [(0, pmax)] * H + [(0, None)] * (3 * H + 1)
        res = linprog(cost, A_ub=np.array(rows), b_ub=np.array(rhs), bounds=bounds, method="highs")
        if not res.success:
            return Decision(pmax if V0 < v_min else 0.0, f"MPC cozulemedi ({res.message}); guvenli varsayilan")

        p = res.x[P]
        return Decision(float(p[0]), self._explain(p, price, pv_kwh, temp_fc, res.x[SL], V0, v_min,
                                                    v_fresh, conflict, k))

    def _explain(self, p, price, pv, temp_fc, s_low, V0, v_min, v_fresh, conflict, k):
        """Her karar icin kisa gerekce (operatore gosterilir)."""
        c = self.cfg
        period = "gece" if price[0] == c.tariff.gece else "puant" if price[0] == c.tariff.puant else "gunduz"
        parts = []
        if p[0] > 0.1:
            if pv[0] >= k * p[0] * 0.8:
                parts.append(f"gunes uretimi pompayi karsiliyor ({pv[0]:.1f} kWh)")
            elif period == "gece":
                parts.append(f"gece tarifesi ({price[0]:.2f} TL/kWh)")
            else:
                parts.append(f"{period} tarifesine ragmen pompalama: rezerv/talep geregi")
        else:
            cheaper = np.where(price < price[0] - 0.01)[0]
            if cheaper.size:
                parts.append(f"{int(cheaper[0])} saat sonra daha ucuz enerji bekleniyor")
            else:
                parts.append("depo yeterli")
        if temp_fc.max() >= 28:
            parts.append(f"onumuzdeki 24 saatte {temp_fc.max():.0f} C bekleniyor, talep artisi hesaba katildi")
        if s_low.max() > 1e-6:
            parts.append("rezerv tamponu siniri aktif")
        if conflict:
            parts.append("dusuk tuketim: rezerv ile su tazeligi catisiyor, rezerv oncelikli")
        elif V0 > 0.95 * v_fresh:
            parts.append("su tazeligi icin depo daha dusuk tutuluyor")
        return "; ".join(parts)
