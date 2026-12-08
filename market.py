"""ABD hisse verisi (Yahoo Finance) ve S&P 500 listesi. Hesap gerekmez."""
import io
import os
import ssl
import time as _time
import urllib.request
from datetime import datetime, time
from zoneinfo import ZoneInfo

import certifi
import pandas as pd
import yfinance as yf

NY = ZoneInfo("America/New_York")
SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
SP500_CACHE = "state/sp500.txt"
SECTOR_CACHE = "state/sp500_sectors.json"


def sp500_symbols() -> list[str]:
    """S&P 500 hisseleri (Wikipedia). Haftada bir yenilenir, arada dosyadan okunur."""
    if os.path.exists(SP500_CACHE) and _time.time() - os.path.getmtime(SP500_CACHE) < 7 * 86400:
        with open(SP500_CACHE) as f:
            return f.read().split()
    req = urllib.request.Request(SP500_URL, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context(cafile=certifi.where())).read().decode()
    table = pd.read_html(io.StringIO(html))[0]
    syms = sorted(s.replace(".", "-") for s in table["Symbol"])   # BRK.B -> BRK-B (Yahoo)
    os.makedirs("state", exist_ok=True)
    if "GICS Sector" in table:
        import json
        with open(SECTOR_CACHE, "w") as f:
            json.dump({s.replace(".", "-"): sec for s, sec in zip(table["Symbol"], table["GICS Sector"])}, f)
    with open(SP500_CACHE, "w") as f:
        f.write("\n".join(syms))
    return syms


def sector_map() -> dict[str, str]:
    """{hisse: GICS sektörü}. Yoksa S&P 500 listesini yeniden çeker."""
    import json
    if not os.path.exists(SECTOR_CACHE):
        if os.path.exists(SP500_CACHE):
            os.remove(SP500_CACHE)          # önbelleği tazele ki sektörler de yazılsın
        try:
            sp500_symbols()
        except Exception:
            return {}
    try:
        with open(SECTOR_CACHE) as f:
            return json.load(f)
    except Exception:
        return {}


def fetch_closes(symbols: list[str], period: str = "2y") -> pd.DataFrame:
    """Günlük düzeltilmiş kapanışlar: satırlar tarih, sütunlar hisse. Tek toplu istek."""
    df = yf.download(symbols, period=period, interval="1d", auto_adjust=True,
                     progress=False, threads=True, group_by="column")
    closes = df["Close"] if isinstance(df.columns, pd.MultiIndex) else df[["Close"]].rename(columns={"Close": symbols[0]})
    return closes.dropna(axis=1, thresh=int(len(closes) * 0.9)).ffill()


def market_open(now: datetime | None = None) -> bool:
    """Ana seans: hafta içi 09:30-16:00 New York. Gece seansında (21:00-04:00) hacim çok düşük
    olduğu için bot alım-satımı ana seansta yapar."""
    now = (now or datetime.now(NY)).astimezone(NY)
    return now.weekday() < 5 and time(9, 30) <= now.time() <= time(16, 0)
