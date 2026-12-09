"""Canlı panel verisi: her turda state/dashboard.json yazılır (ajanların son çalışması, portföy, işlemler, değer geçmişi,
Claude harcaması). Panel sayfası bu dosyayı okur."""
import csv
import json
import os
from datetime import datetime, timezone

PATH = "state/dashboard.json"

AGENTS = [  # (ajan, görev, ne zaman)
    ("Regime", "Piyasa modu ve pozisyon sınırı (SPY + VIX)", "her tur"),
    ("Scanner", "S&P 500 momentum taraması", "her tur"),
    ("Exit", "Stop, iz süren stop, trend kırılması", "her tur"),
    ("Risk", "Kayıp limitleri, kill switch", "her tur"),
    ("News", "Haber duygusu, ciddi olay nöbeti", "her tur"),
    ("Entry", "Kısa liste", "boş yer varsa"),
    ("Sector", "Sektör yığılmasını engeller", "kısa liste"),
    ("Earnings", "Bilançoya 3 gün kala almaz", "kısa liste"),
    ("Insider", "Şirket içi alımlar (SEC Form 4)", "kısa liste"),
    ("Analyst", "Claude ile onay / veto", "kısa liste"),
    ("Budget", "Pozisyon büyüklüğü", "alımda"),
    ("Broker", "Kağıt alım / satım", "işlemde"),
    ("Journal", "Kapanan işlemleri sinyalleriyle kaydeder", "satışta"),
    ("News feed", "News Telegram grubuna haber kartları", "her tur"),
    ("Morning brief", "09:00 sabah özeti", "hafta içi 09:00"),
]


def _load() -> dict:
    try:
        return json.load(open(PATH))
    except (OSError, ValueError):
        return {}


def _rows(path: str) -> list[dict]:
    try:
        return list(csv.DictReader(open(path)))
    except OSError:
        return []


def write(cfg, state: dict, prices=None, activity: dict | None = None, market: str = "açık"):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    old = _load()
    prev_agents = {a["agent"]: a for a in old.get("agents", [])}
    prev_px = {p["symbol"]: p["price"] for p in old.get("positions", [])}
    agents = []
    for name, role, when in AGENTS:
        a = dict(prev_agents.get(name) or {"agent": name, "status": "henüz çalışmadı", "output": "", "last_run": ""})
        a.update(agent=name, role=role, when=when)
        if activity and name in activity:
            a.update(activity[name], last_run=now)
        agents.append(a)

    try:
        sectors = json.load(open("state/sp500_sectors.json"))
    except (OSError, ValueError):
        sectors = {}
    positions, invested = [], 0.0
    for sym, p in state.get("positions", {}).items():
        px = float(prices[sym]) if prices is not None and sym in prices else float(prev_px.get(sym, p["entry"]))
        value = p["qty"] * px
        invested += value
        positions.append({"symbol": sym, "sector": sectors.get(sym, ""), "qty": round(p["qty"], 6),
                          "entry": round(p["entry"], 2), "price": round(px, 2), "value": round(value, 2),
                          "pnl": round(value - p["cost"], 2), "pnl_pct": round((value / p["cost"] - 1) * 100, 2)})
    equity = state.get("cash", 0.0) + invested

    trades = [{"time": t["time"][:16].replace("T", " "), "symbol": t["pair"], "side": "AL" if t["side"] == "BUY" else "SAT",
               "price": float(t["price"]), "value": float(t["value"]),
               "pnl": float(t["pnl"]) if t.get("pnl") else None, "reason": t["reason"]}
              for t in _rows(cfg.log_file)][-25:][::-1]
    history = [{"date": r["date"], "equity": float(r["equity"]), "day_pnl": float(r["day_pnl"])}
               for r in _rows("state/daily_summary.csv")]
    try:
        spend = json.load(open("state/claude_spend.json"))
    except (OSError, ValueError):
        spend = {"total": 0.0, "days": {}}
    regime = next((a for a in agents if a["agent"] == "Regime"), {})
    summary = [{
        "updated": now, "market": market, "equity": round(equity, 2), "start": cfg.starting_capital,
        "total_pnl": round(equity - cfg.starting_capital, 2),
        "total_pct": round((equity / cfg.starting_capital - 1) * 100, 2),
        "cash": round(state.get("cash", 0.0), 2), "positions": len(positions),
        "trades": len(_rows(cfg.log_file)), "regime": regime.get("status", ""),
        "claude_spend": round(spend.get("total", 0.0), 3), "claude_budget": cfg.claude_total_budget,
    }]
    os.makedirs("state", exist_ok=True)
    json.dump({"summary": summary, "agents": agents, "positions": positions, "trades": trades, "history": history},
              open(PATH, "w"), ensure_ascii=False, indent=1)
