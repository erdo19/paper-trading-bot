"""Strateji v2: S&P 500 momentum + trend filtresi.

Fikir: Son aylarda en güçlü yükselen ve uzun vadeli trendi yukarı olan hisseleri tut,
trendi bozulanı sat. Az işlem = az ücret.
"""
import pandas as pd


def rsi(series: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    d = series.diff()
    up = d.clip(lower=0).rolling(period).mean()
    down = (-d.clip(upper=0)).rolling(period).mean()
    return 100 - 100 / (1 + up / down)


def compute(closes: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Tüm tarihler ve hisseler için göstergeleri bir kerede hesaplar."""
    return {
        "close": closes,
        "sma50": closes.rolling(50).mean(),
        "sma200": closes.rolling(200).mean(),
        "rsi": rsi(closes),
        # 6 aylık getiri, son 1 ay hariç (klasik momentum; kısa vadeli geri dönüşü dışlar)
        "mom": closes.shift(21) / closes.shift(126) - 1,
    }


def market_bull(ind: dict, i: int, regime_symbol: str = "SPY") -> bool:
    """SPY 200 günlük ortalamanın üstündeyse piyasa yukarı trendde sayılır."""
    return bool(ind["close"][regime_symbol].iloc[i] > ind["sma200"][regime_symbol].iloc[i])


def ranked_candidates(ind: dict, i: int, regime_symbol: str = "SPY") -> list[tuple[str, float]]:
    """i. gündeki alınabilir hisseler, momentum skoruna göre büyükten küçüğe.
    Piyasa düşüşteyken de kendi trendi güçlü hisseler listelenir; pozisyon sayısını bot.py sınırlar."""
    c, s50, s200, r, m = (ind[k].iloc[i] for k in ("close", "sma50", "sma200", "rsi", "mom"))
    ok = (c > s200) & (s50 > s200) & (c > s50) & (r < 75) & (m > 0)
    scores = m[ok].dropna().sort_values(ascending=False)
    return [(sym, float(v)) for sym, v in scores.items() if sym != regime_symbol and not sym.startswith("^")]


def should_exit(ind: dict, i: int, sym: str, rank: int | None, keep_top: int) -> str | None:
    """Trend bozulduysa ya da momentum sıralamasında çok geriye düştüyse çık."""
    c, s50 = ind["close"][sym].iloc[i], ind["sma50"][sym].iloc[i]
    if c < s50:
        return "trend bozuldu (fiyat < SMA50)"
    if rank is None or rank >= keep_top:
        return f"momentum sıralaması düştü (ilk {keep_top} dışında)"
    return None


def snapshot(ind: dict, i: int, sym: str) -> dict:
    return {k: float(ind[k][sym].iloc[i]) for k in ("close", "sma50", "sma200", "rsi", "mom")}
