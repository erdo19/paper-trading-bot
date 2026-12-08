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


def _url(item: dict) -> str:
    c = item.get("content") or {}
    for k in ("canonicalUrl", "clickThroughUrl"):
        if isinstance(c.get(k), dict) and c[k].get("url"):
            return c[k]["url"]
    return item.get("link") or ""


def _image(item: dict) -> str:
    """Haberin küçük resmi (Yahoo thumbnail); en büyük çözünürlüğü seçer."""
    c = item.get("content") or {}
    th = c.get("thumbnail") or item.get("thumbnail") or {}
    res = th.get("resolutions") or []
    if res:
        best = max(res, key=lambda r: (r.get("width") or 0))
        return best.get("url") or ""
    return th.get("originalUrl") or ""


def _when(item: dict) -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.fromtimestamp(_ts(item), ZoneInfo("America/Toronto")).strftime("%d.%m %H:%M")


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
        self.seen = {}           # bu turda okunan başlıklar: başlık -> (hisse, link, resim, saat)
        self.held = set()        # elimizdeki hisseler (mesajda işaretlenir)


    def headlines(self, sym: str, hours: int = 48, limit: int = 8) -> list[str]:
        try:
            items = yf.Ticker(sym).news or []
        except Exception:
            return []
        cutoff = time.time() - hours * 3600
        fresh = [x for x in items if _ts(x) >= cutoff and _title(x)][:limit]
        for x in fresh:
            self.seen.setdefault(_title(x), (sym, _url(x), _image(x), _when(x)))
        return [_title(x) for x in fresh]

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

    def telegram_digest(self, sent_file: str = "state/news_sent.json", max_items: int = 8):
        """Bu turda okunan, daha önce gönderilmemiş haberleri Telegram'a fotoğraflı kartlar olarak yollar.
        Bir turda en fazla max_items haber; kalanlar sonraki turda gider. Ciddi olaylar öne alınır."""
        import html, json, os, time as _t
        from notify import news_chat_id, send_rich
        try:
            if not news_chat_id():
                print("Haber grubu bulunamadı: Telegram'da bir grup açıp botu ekleyin ve gruba /start yazın.", flush=True)
                return
        except Exception as e:
            print(f"Haber grubu alınamadı: {type(e).__name__}", flush=True)
            return
        try:
            sent = json.load(open(sent_file))
        except (OSError, ValueError):
            sent = []
        new = [(t, *v) for t, v in self.seen.items() if t not in sent]
        if not new:
            return
        def order(x):
            return (0 if self.red_flags([x[0]]) else 1, x[1])
        done = []
        for t, sym, url, img, pub in sorted(new, key=order)[:max_items]:
            sc = self.sentiment([t])
            if self.red_flags([t]):
                tag = "🚩 CİDDİ OLAY"
            else:
                tag = "🟢 Olumlu" if sc > 0 else "🔴 Olumsuz" if sc < 0 else "⚪ Nötr"
            held = " · 📌 elimizde" if sym in self.held else ""
            body = (f"📰 <b>{html.escape(t)}</b>\n\n"
                    f"🏷 <code>{sym}</code>{held}\n{tag}" + (f" · 🕒 {pub}" if pub else "")
                    + (f'\n\n<a href="{html.escape(url)}">Haberi oku →</a>' if url else ""))
            if send_rich(body, img, news=True):
                done.append(t)
            _t.sleep(1.1)                                  # Telegram hız sınırı
        if done:
            sent = (sent + done)[-1000:]
            os.makedirs(os.path.dirname(sent_file), exist_ok=True)
            json.dump(sent, open(sent_file, "w"))
