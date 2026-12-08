"""Insider ajanı: şirket yöneticilerinin son 90 günde kendi hisselerinden ALIM yapıp yapmadığına bakar
(SEC Form 4 verisi, Yahoo Finance üzerinden, ücretsiz). Kongre verisinden çok daha hızlı bildirilir (2 iş günü)."""
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf


class InsiderAgent:
    def __init__(self, cfg, days: int = 90):
        self.cfg = cfg
        self.days = days

    def run(self, sym: str) -> dict:
        try:
            df = yf.Ticker(sym).insider_transactions
        except Exception:
            return {"buys": 0, "value": 0.0}
        if df is None or len(df) == 0:
            return {"buys": 0, "value": 0.0}
        text = df.get("Text", pd.Series([""] * len(df))).astype(str) + " " + \
            df.get("Transaction", pd.Series([""] * len(df))).astype(str)
        buys = df[text.str.contains("Purchase", case=False, na=False)]
        if "Start Date" in buys:
            cutoff = datetime.now() - timedelta(days=self.days)
            buys = buys[pd.to_datetime(buys["Start Date"], errors="coerce") >= cutoff]
        value = float(pd.to_numeric(buys.get("Value", pd.Series(dtype=float)), errors="coerce").fillna(0).sum())
        return {"buys": int(len(buys)), "value": value}
