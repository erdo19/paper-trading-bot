"""2. News ajanı: Yahoo Finance'teki son haber başlıklarını okur ve basit bir duygu puanı çıkarır.
Ücretsizdir, anahtar gerekmez. Başlıklar Analyst ajanına da iletilir."""
import re
import time

import yfinance as yf

POSITIVE = {"beat", "beats", "surge", "surges", "soar", "soars", "jump", "jumps", "rally", "record", "upgrade",
            "upgraded", "raises", "raised", "strong", "growth", "approval", "approved", "wins", "win", "outperform",
            "bullish", "profit", "gains", "rises", "rise", "expands", "partnership", "breakthrough"}
NEGATIVE = {"miss", "misses", "plunge", "plunges", "drop", "drops", "fall", "falls", "slump", "downgrade",
            "downgraded", "cuts", "cut", "weak", "lawsuit", "probe", "investigation", "recall", "fraud", "loss",
            "losses", "bearish", "warning", "warns", "decline", "declines", "layoffs", "halt", "lowers", "slashes",
            "bankruptcy", "delay", "delays", "fails", "failed", "tumbles", "sinks"}


# Ciddi olaylar: tek başlıkta görülse bile pozisyonu tehlikeye atar.
RED_FLAGS = [
    "fraud", "bankruptcy", "chapter 11", "sec probe", "sec investigation", "doj", "subpoena", "indicted",
    "accounting irregularit", "restatement", "restate", "delist", "short seller", "short report",
    "guidance cut", "cuts guidance", "lowers guidance", "slashes guidance", "withdraws guidance",
    "profit warning", "ceo resigns", "ceo steps down", "cfo resigns", "fda rejects", "complete response letter",
    "trial fails", "failed trial", "recall", "data breach", "going concern", "default",
]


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

    @staticmethod
    def red_flags(titles: list[str]) -> list[str]:
        """Ciddi olay içeren başlıklar."""
        return [t for t in titles if any(f in t.lower() for f in RED_FLAGS)]

    def run(self, sym: str) -> dict:
        titles = self.headlines(sym)
        return {"titles": titles, "sentiment": self.sentiment(titles), "red_flags": self.red_flags(titles)}

    def watch(self, sym: str) -> str | None:
        """Elimizdeki hisse için: kötü haber varsa satış nedeni döndürür, yoksa None.
        Son 24 saatte ciddi olay başlığı ya da en az 2 başlıkla güçlü olumsuz hava (puan <= -0.6)."""
        titles = self.headlines(sym, hours=24)
        flags = self.red_flags(titles)
        if flags:
            return f"ciddi haber: \"{flags[0][:120]}\""
        score = self.sentiment(titles)
        if len(titles) >= 2 and score <= -0.6:
            return f"olumsuz haber akışı (puan {score:+.2f}): \"{titles[0][:120]}\""
        return None
