"""Aracı katmanı. PaperBroker gerçek para kullanmaz; durumu JSON dosyasında tutar."""
import csv
import json
import os
from datetime import datetime, timezone

from notify import notify


class PaperBroker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.state = self._load()

    # ---------- durum ----------
    def _load(self) -> dict:
        if os.path.exists(self.cfg.state_file):
            with open(self.cfg.state_file) as f:
                return json.load(f)
        return {"cash": self.cfg.starting_capital, "positions": {}, "day": "",
                "day_start_equity": self.cfg.starting_capital, "trades_today": 0, "halted": False}

    def save(self):
        os.makedirs(os.path.dirname(self.cfg.state_file) or ".", exist_ok=True)
        with open(self.cfg.state_file, "w") as f:
            json.dump(self.state, f, indent=2)

    def equity(self, prices) -> float:
        return self.state["cash"] + sum(p["qty"] * float(prices[sym]) for sym, p in self.state["positions"].items())

    # ---------- emirler ----------
    def buy(self, pair: str, value: float, price: float, reason: str, ts: str | None = None):
        fill = price * (1 + self.cfg.slippage_pct)
        fee = value * self.cfg.fee_pct + self.cfg.fee_per_order
        qty = (value - fee) / fill
        self.state["cash"] -= value
        self.state["positions"][pair] = {"qty": qty, "entry": fill, "peak": fill, "cost": value}
        self.state["trades_today"] += 1
        self._log(ts, pair, "BUY", qty, fill, fee, value, reason)

    def sell(self, pair: str, price: float, reason: str, ts: str | None = None) -> float:
        pos = self.state["positions"].pop(pair)
        fill = price * (1 - self.cfg.slippage_pct)
        gross = pos["qty"] * fill
        fee = gross * self.cfg.fee_pct + self.cfg.fee_per_order
        proceeds = gross - fee
        self.state["cash"] += proceeds
        self.state["trades_today"] += 1
        self._log(ts, pair, "SELL", pos["qty"], fill, fee, proceeds, reason, pnl=proceeds - pos["cost"])
        return proceeds - pos["cost"]

    def _log(self, ts, pair, side, qty, price, fee, value, reason, pnl=None):
        os.makedirs(os.path.dirname(self.cfg.log_file) or ".", exist_ok=True)
        new = not os.path.exists(self.cfg.log_file)
        with open(self.cfg.log_file, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "pair", "side", "qty", "price", "fee", "value", "pnl", "reason"])
            w.writerow([ts or datetime.now(timezone.utc).isoformat(timespec="seconds"), pair, side,
                        f"{qty:.6f}", f"{price:.2f}", f"{fee:.4f}", f"{value:.2f}",
                        "" if pnl is None else f"{pnl:.2f}", reason])
        if not self.cfg.state_file.startswith("state/backtest"):
            from zoneinfo import ZoneInfo
            when = datetime.now(ZoneInfo("America/Toronto")).strftime("%d.%m.%Y %H:%M:%S")
            lines = [f"Tarih: {when} (Toronto)", f"Adet: {qty:.4f}", f"Fiyat: ${price:.2f}", f"Tutar: ${value:.2f}"]
            if pnl is not None:
                lines.append(f"Kâr/Zarar: ${pnl:+.2f}")
            lines.append(f"Neden: {reason[:120]}")
            notify(f"{'🟢 ALIM' if side == 'BUY' else '🔴 SATIŞ'} {pair} (kağıt)", "\n".join(lines))


class LiveBroker:
    """Gerçek para ile işlem. Bilinçli olarak devre dışı.

    Etka açıkça onay verene kadar burada emir gönderen kod yok. Onaydan sonra Interactive Brokers'ın
    resmi API'si ile doldurulacak (sadece ABD hisseleri, para çekme yetkisi olmadan).
    """

    def __init__(self, cfg):
        raise SystemExit("Canlı işlem kapalı. Önce kağıt modunda sonuçları birlikte değerlendirelim.")
