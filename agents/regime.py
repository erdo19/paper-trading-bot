"""Regime ajanı: VIX (korku endeksi) ve SPY trendine göre piyasa modunu ve pozisyon sayısını belirler.

saldırı : SPY > 200g ort. ve VIX < 20   -> 5 pozisyon
normal  : SPY > 200g ort.               -> 3 pozisyon
savunma : SPY < 200g ort. ya da VIX >= 25 -> 2 pozisyon
kriz    : VIX >= 35                     -> yeni alım yok
"""
import math

VIX = "^VIX"


class RegimeAgent:
    def __init__(self, cfg):
        self.cfg = cfg

    def run(self, ind, i) -> dict:
        c, s200 = ind["close"], ind["sma200"]
        spy_up = bool(c[self.cfg.regime_symbol].iloc[i] > s200[self.cfg.regime_symbol].iloc[i])
        vix = float(c[VIX].iloc[i]) if VIX in c.columns else float("nan")
        has_vix = not math.isnan(vix)
        if has_vix and vix >= 35:
            mode, cap = "kriz", 0
        elif not spy_up or (has_vix and vix >= 25):
            mode, cap = "savunma", self.cfg.bear_max_positions
        elif has_vix and vix < 20:
            mode, cap = "saldırı", self.cfg.max_positions
        else:
            mode, cap = "normal", 3
        vix_txt = f"VIX {vix:.1f}" if has_vix else "VIX yok"
        return {"mode": mode, "cap": cap, "spy_up": spy_up, "vix": vix if has_vix else None,
                "reason": f"{mode} (SPY {'200g ort. üstünde' if spy_up else '200g ort. altında'}, {vix_txt})"}
