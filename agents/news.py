"""2. News ajanı: Yahoo Finance'teki son haber başlıklarını okur ve basit bir duygu puanı çıkarır.
Ücretsizdir, anahtar gerekmez. Başlıklar Analyst ajanına da iletilir."""
import re
import time

import yfinance as yf

POSITIVE = {"beat", "beats", "surge", "surges", "soar", "soars", "jump", "jumps", "rally", "record", "upgrade",
            "upgraded", "raises", "raised", "strong", "growth", "approval", "approved", "wins", "win", "outperform",
            "buy", "bullish", "profit", "gains", "rises", "rise", "expands", "partnership", "breakthrough"}
NEGATIVE = {"miss", "misses", "plunge", "plunges", "drop", "drops", "fall", "falls", "slump", "downgrade",
            "downgraded", "cuts", "cut", "weak", "lawsuit", "probe", "investigation", "recall", "fraud", "loss",
            "losses", "bearish", "sell", "warning", "warns", "decline", "declines", "layoffs", "halt", "sec",
            "bankruptcy", "delay", "delays", "fails", "failed", "tumbles", "sinks"}


def _title(item: dict) -> str:
    c = item.get("content") or {}
    return c.get("title") or item.get("title") or ""


def _ts(item: dict) -> float:
    c = item.get("content") or {}
    if item.get("providerPublishTime"):
        return float(item["providerPublishTime"])
    if c.get("pubDate"):
        from datetime import datetime
        try:
            return datetime.fromisoformat(c["pubDate"].replace("Z", "+00:00")).timestamp()
        except ValueError:
            return time.time()
    return time.time()


class NewsAgent:
    def __init__(self, cfg):
        self.cfg = cfg

    def headlines(self, sym: str, hours: int = 48, limit: int = 8) -> list[str]:
        try:
            items = yf.Ticker(sym).news or []
        except Exception:
            return []
        cutoff = time.time() - hours * 3600
        return [t for t in (_title(x) for x in items if _ts(x) >= cutoff) if t][:limit]

    @staticmethod
    def sentiment(titles: list[str]) -> float:
        """-1 (çok olumsuz) ile +1 (çok olumlu) arası. Haber yoksa 0."""
        pos = neg = 0
        for t in titles:
            words = set(re.findall(r"[a-z]+", t.lower()))
            pos += len(words & POSITIVE)
            neg += len(words & NEGATIVE)
        return 0.0 if pos + neg == 0 else (pos - neg) / (pos + neg)

    def run(self, sym: str) -> dict:
        titles = self.headlines(sym)
        return {"titles": titles, "sentiment": self.sentiment(titles)}
