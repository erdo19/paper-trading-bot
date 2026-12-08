"""News grubunun ek yayınları (hepsi ücretsiz Yahoo verisi; sadece sabah özeti Claude kullanır, bütçe içinde):
- Büyük hareketler: gün içinde %5'ten fazla oynayan S&P 500 hisseleri, varsa son başlıkla
- Analist not / hedef fiyat değişiklikleri (elimizdeki, incelenen ve büyük hareket eden hisseler)
- Haftalık bilanço takvimi (büyük şirketler) ve bilanço sonucu kartları
- 09:00 ET sabah özeti: vadeli işlemler, gece haberleri, günün ekonomik takvimi
Aynı içerik iki kez gönderilmez (state/news_sent.json), her türün tur başına üst sınırı var."""
import html
import json
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import yfinance as yf

from notify import news_chat_id, send_rich

NY = ZoneInfo("America/New_York")
SENT_FILE = "state/news_sent.json"
WEEK_FILE = "state/earnings_week.json"
MEGA = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "BRK-B", "JPM", "LLY", "V", "UNH",
        "XOM", "MA", "COST", "WMT", "NFLX", "ORCL", "AMD", "CRM", "ADBE", "PLTR", "BAC", "JNJ", "HD", "KO", "PG"]
FUTURES = [("S&P 500 vadeli", "ES=F"), ("Nasdaq vadeli", "NQ=F"), ("Dow vadeli", "YM=F"), ("VIX", "^VIX"),
           ("Petrol", "CL=F"), ("Altın", "GC=F"), ("Bitcoin", "BTC-USD"), ("10Y faiz", "^TNX")]


def _sent() -> list:
    try:
        return json.load(open(SENT_FILE))
    except (OSError, ValueError):
        return []


def post(key: str, body: str, img: str = "") -> bool:
    """Tekrarsız gönderim."""
    sent = _sent()
    if key in sent:
        return False
    if not news_chat_id():
        return False
    ok = send_rich(body, img, news=True)
    if ok:
        sent = (sent + [key])[-1500:]
        os.makedirs("state", exist_ok=True)
        json.dump(sent, open(SENT_FILE, "w"))
        time.sleep(1.1)
    return ok


def _today() -> str:
    return datetime.now(NY).date().isoformat()


def _chg(sym: str) -> tuple[float, float] | None:
    try:
        c = yf.Ticker(sym).history(period="5d")["Close"].dropna()
        return float(c.iloc[-1]), float(c.iloc[-1] / c.iloc[-2] - 1)
    except Exception:
        return None


# ---- Büyük hareketler ----
def big_moves(ind, news_agent, threshold: float = 0.05, cap: int = 5) -> list[str]:
    close = ind["close"]
    if len(close) < 2:
        return []
    chg = (close.iloc[-1] / close.iloc[-2] - 1).dropna()
    chg = chg[[s for s in chg.index if not s.startswith("^") and s != "SPY"]]
    movers = chg[chg.abs() >= threshold].sort_values(key=abs, ascending=False).head(cap)
    out = []
    for sym, c in movers.items():
        titles = news_agent.headlines(sym, hours=24, limit=3)
        img = ""
        if titles and titles[0] in news_agent.seen:
            img = news_agent.seen.pop(titles[0])[2]      # haber kartı olarak ayrıca gönderilmesin
        arrow = "🚀" if c > 0 else "📉"
        why = f"\n\n📰 {html.escape(titles[0])}" if titles else "\n\n(Henüz açıklayıcı haber yok)"
        body = (f"{arrow} <b>BÜYÜK HAREKET: {sym} {c*100:+.1f}%</b>\n"
                f"Fiyat ${float(close[sym].iloc[-1]):.2f}{why}")
        if post(f"move:{_today()}:{sym}", body, img):
            out.append(sym)
    return out


# ---- Analist not değişiklikleri ----
def rating_changes(symbols, days: int = 2, cap: int = 4):
    cutoff = datetime.now(NY) - timedelta(days=days)
    n = 0
    for sym in dict.fromkeys(symbols):
        if n >= cap:
            break
        try:
            df = yf.Ticker(sym).upgrades_downgrades
        except Exception:
            continue
        if df is None or len(df) == 0:
            continue
        df = df.reset_index()
        for _, r in df.head(5).iterrows():
            when = r.get("GradeDate")
            try:
                when = when.tz_localize(NY) if when.tzinfo is None else when
            except Exception:
                continue
            if when < cutoff:
                continue
            act = str(r.get("Action", "")).lower()
            icon = {"up": "⬆️", "down": "⬇️", "init": "🆕"}.get(act, "↔️")
            pt = ""
            if r.get("currentPriceTarget"):
                prev = r.get("priorPriceTarget")
                pt = f"\n🎯 Hedef fiyat: ${float(r['currentPriceTarget']):.0f}" + (
                    f" (önceki ${float(prev):.0f})" if prev else "")
            body = (f"{icon} <b>ANALİST: {sym} — {html.escape(str(r.get('Firm', '')))}</b>\n"
                    f"{html.escape(str(r.get('FromGrade', '') or '—'))} → <b>{html.escape(str(r.get('ToGrade', '')))}</b>{pt}")
            if post(f"rating:{sym}:{r.get('Firm')}:{when.date()}", body):
                n += 1
                if n >= cap:
                    break


# ---- Bilançolar ----
def earnings_week() -> list[tuple[str, str]]:
    today = datetime.now(NY).date()
    week = []
    for sym in MEGA:
        try:
            cal = yf.Ticker(sym).calendar or {}
            d = (cal.get("Earnings Date") or [None])[0]
        except Exception:
            continue
        if d and 0 <= (d - today).days <= 7:
            week.append((d.isoformat(), sym))
    week.sort()
    os.makedirs("state", exist_ok=True)
    json.dump(week, open(WEEK_FILE, "w"))
    return week


def earnings_results():
    """Takvimdeki şirketlerden son 24 saatte bilanço açıklayanların sonucu."""
    try:
        week = json.load(open(WEEK_FILE))
    except (OSError, ValueError):
        return
    today = datetime.now(NY).date()
    for d, sym in week:
        if abs((datetime.fromisoformat(d).date() - today).days) > 1:
            continue
        try:
            ed = yf.Ticker(sym).earnings_dates
            row = ed[ed["Reported EPS"].notna()].iloc[0]
            rep_date = ed[ed["Reported EPS"].notna()].index[0]
        except Exception:
            continue
        if (datetime.now(NY) - rep_date.to_pydatetime()).days > 1:
            continue
        est, act = row.get("EPS Estimate"), row.get("Reported EPS")
        surprise = row.get("Surprise(%)")
        beat = act >= est if est == est and est is not None else None
        icon = "✅" if beat else "❌" if beat is False else "📊"
        px = _chg(sym)
        move = f"\nHisse: {px[1]*100:+.1f}% (${px[0]:.2f})" if px else ""
        body = (f"{icon} <b>BİLANÇO: {sym}</b>\n"
                f"Hisse başı kâr: ${act:.2f} (beklenti ${est:.2f})"
                + (f"\nSürpriz: {surprise:+.1f}%" if surprise == surprise and surprise is not None else "")
                + move)
        post(f"earn:{sym}:{rep_date.date()}", body)


# ---- Sabah özeti ----
def morning_brief(analyst=None):
    now = datetime.now(NY)
    lines = []
    for name, sym in FUTURES:
        r = _chg(sym)
        if r:
            dot = "🟢" if r[1] > 0 else "🔴" if r[1] < 0 else "⚪"
            lines.append(f"{dot} {name}: {r[0]:,.2f} ({r[1]*100:+.2f}%)")
    week = earnings_week() if now.weekday() == 0 or not os.path.exists(WEEK_FILE) else json.load(open(WEEK_FILE))
    today_earn = [s for d, s in week if d == now.date().isoformat()]
    body = f"☀️ <b>SABAH ÖZETİ — {now:%d.%m.%Y}</b>\n\n<b>Piyasa öncesi</b>\n" + "\n".join(lines)
    if today_earn:
        body += f"\n\n<b>Bugün bilanço</b>: {', '.join(today_earn)}"
    if now.weekday() == 0 and week:
        body += "\n\n<b>Bu haftanın bilançoları</b>\n" + "\n".join(
            f"• {datetime.fromisoformat(d):%a %d.%m}: {s}" for d, s in week)
    if analyst is not None and analyst.use_claude and analyst.budget_left():
        try:
            from pydantic import BaseModel

            class Brief(BaseModel):
                overnight: list[str]      # gece önemli haberler, Türkçe, en fazla 5 madde
                calendar: list[str]       # bugünün ekonomik takvimi (saat ET), Türkçe
                takeaway: str             # tek cümle Türkçe yorum

            b = analyst._call(
                "You are a markets editor. You MUST call the web_search tool before answering; never write news from memory. "
                "Only include items you found in search results from the last 24 hours. Write in Turkish. Be factual and brief.",
                f"Today is {now:%A %d %B %Y}. List (1) up to 5 market-moving overnight/pre-market news items for US "
                "stocks (Fed, macro data, tariffs, statements by Trump, Elon Musk, Jensen Huang or other key figures, "
                "big company news), (2) today's US economic calendar with ET times (CPI, jobs, Fed speakers, FOMC), "
                "and (3) a one-sentence takeaway. Write everything in Turkish.",
                Brief, searches=3)
            if b and not getattr(analyst, "last_searches", 0):
                b = None                      # arama yapılmadıysa uydurma riski: Claude bölümünü ekleme
            if b:
                if b.overnight:
                    body += "\n\n<b>Gece öne çıkanlar</b>\n" + "\n".join(f"• {html.escape(x)}" for x in b.overnight[:5])
                if b.calendar:
                    body += "\n\n<b>Bugünün ekonomik takvimi</b>\n" + "\n".join(f"🗓 {html.escape(x)}" for x in b.calendar[:6])
                if b.takeaway:
                    body += f"\n\n💡 {html.escape(b.takeaway)}"
        except Exception as e:
            print(f"Sabah özeti Claude hatası: {type(e).__name__}", flush=True)
    post(f"brief:{now.date()}", body)
