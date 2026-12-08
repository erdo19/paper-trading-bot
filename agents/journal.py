"""Journal ajanı: her kapanan işlemi giriş sinyalleriyle birlikte kaydeder ve haftalık
"hangi sinyal gerçekten kazandırdı" raporu çıkarır."""
import csv
import os

PATH = "state/journal.csv"
FIELDS = ["closed_at", "symbol", "pnl", "pnl_pct", "exit_reason", "regime", "sector", "momentum",
          "news_sentiment", "insider_buys", "analyst_conf", "analyst_by", "days_held"]


class JournalAgent:
    def __init__(self, cfg):
        self.cfg = cfg

    def record(self, sym: str, pos: dict, pnl: float, exit_reason: str, ts):
        sig = pos.get("signals", {})
        from datetime import datetime
        opened = sig.get("opened_at")
        days = ""
        if opened:
            try:
                days = (ts - datetime.fromisoformat(opened)).days
            except Exception:
                pass
        row = {"closed_at": ts.isoformat(), "symbol": sym, "pnl": f"{pnl:.2f}",
               "pnl_pct": f"{pnl / pos['cost'] * 100:.2f}" if pos.get("cost") else "",
               "exit_reason": exit_reason, "days_held": days,
               **{k: sig.get(k, "") for k in FIELDS if k in sig}}
        new = not os.path.exists(self.path)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow(row)

    @property
    def path(self):
        return PATH if not self.cfg.state_file.startswith("state/backtest") else "state/backtest_journal.csv"

    def weekly_report(self) -> str | None:
        if not os.path.exists(self.path):
            return None
        rows = list(csv.DictReader(open(self.path)))
        if not rows:
            return None

        def stat(name, pred):
            sel = [r for r in rows if pred(r)]
            if not sel:
                return None
            pnl = [float(r["pnl"]) for r in sel]
            wins = sum(p > 0 for p in pnl)
            return f"{name}: {len(sel)} işlem, kazanma %{wins / len(sel) * 100:.0f}, toplam ${sum(pnl):+.2f}"

        f = lambda r, k: float(r[k]) if r.get(k) not in (None, "") else None
        lines = [stat("Tümü", lambda r: True),
                 stat("Haber olumlu", lambda r: (f(r, "news_sentiment") or 0) > 0),
                 stat("Haber nötr/olumsuz", lambda r: (f(r, "news_sentiment") or 0) <= 0),
                 stat("Insider alımı var", lambda r: (f(r, "insider_buys") or 0) > 0),
                 stat("Insider alımı yok", lambda r: (f(r, "insider_buys") or 0) == 0),
                 stat("Analist güveni ≥0.75", lambda r: (f(r, "analyst_conf") or 0) >= 0.75),
                 stat("Analist güveni <0.75", lambda r: (f(r, "analyst_conf") or 0) < 0.75)]
        for mode in ("saldırı", "normal", "savunma"):
            lines.append(stat(f"Mod: {mode}", lambda r, m=mode: r.get("regime") == m))
        return "\n".join(l for l in lines if l)
