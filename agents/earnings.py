"""Earnings ajanı: bilanço açıklamasına 3 gün ya da daha az kalan hisseleri alım listesinden çıkarır
(bilanço günü fiyat sert sıçrayabilir). Veri: Yahoo Finance, ücretsiz. Sadece kısa listedeki adaylar sorgulanır."""
from datetime import date, datetime

import yfinance as yf


class EarningsAgent:
    def __init__(self, cfg, days: int = 3):
        self.cfg = cfg
        self.days = days

    def next_earnings(self, sym: str) -> date | None:
        try:
            cal = yf.Ticker(sym).calendar or {}
        except Exception:
            return None
        dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
        upcoming = []
        for d in dates or []:
            d = d.date() if isinstance(d, datetime) else d
            if isinstance(d, date) and d >= date.today():
                upcoming.append(d)
        return min(upcoming) if upcoming else None

    def run(self, sym: str) -> dict:
        d = self.next_earnings(sym)
        days = (d - date.today()).days if d else None
        blocked = days is not None and days <= self.days
        return {"date": d.isoformat() if d else None, "days": days, "blocked": blocked}
