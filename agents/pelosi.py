"""11. Pelosi ajanı: Kongre üyelerinin son 60 günde aldığı hisseleri bulur.
Veri: Quiver Quantitative API (QUIVER_API_KEY gerekir, ücretli). Anahtar yoksa pasif kalır.
Not: Üyeler işlemlerini 45 güne kadar geç bildirebilir; bu yüzden sadece ek puan olarak kullanılır."""
import json
import os
import urllib.request
from datetime import datetime, timedelta

QUIVER_URL = "https://api.quiverquant.com/beta/live/congresstrading"


class PelosiAgent:
    def __init__(self, cfg):
        self.cfg = cfg
        self.key = os.environ.get("QUIVER_API_KEY", "").strip()
        self._buys = None

    @property
    def active(self) -> bool:
        return bool(self.key)

    def recent_buys(self, days: int = 60) -> dict[str, list[str]]:
        """{hisse: [üye adları]}"""
        if self._buys is not None:
            return self._buys
        self._buys = {}
        if not self.active:
            return self._buys
        try:
            req = urllib.request.Request(QUIVER_URL, headers={"Authorization": f"Bearer {self.key}",
                                                              "Accept": "application/json"})
            rows = json.load(urllib.request.urlopen(req, timeout=30))
        except Exception as e:
            print(f"Pelosi ajanı veri alamadı: {type(e).__name__}", flush=True)
            return self._buys
        cutoff = (datetime.utcnow() - timedelta(days=days)).date().isoformat()
        for r in rows:
            if str(r.get("Transaction", "")).lower().startswith("purchase") and str(r.get("TransactionDate", "")) >= cutoff:
                self._buys.setdefault(r.get("Ticker", ""), []).append(r.get("Representative", "?"))
        return self._buys

    def run(self, sym: str) -> dict:
        who = self.recent_buys().get(sym, [])
        return {"active": self.active, "bought_by": sorted(set(who))[:3]}
