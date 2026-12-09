"""S&P 500 momentum botu (varsayılan: KAĞIT / simülasyon modu).

Kullanım:
  python bot.py once        # bir tur
  python bot.py loop        # borsa açıkken saatte bir
  python bot.py backtest    # son ~1.5 yılda test (Claude'suz)
  python bot.py status      # bakiye ve pozisyonlar
  python bot.py scan        # şu an en güçlü 10 aday
"""
import os
import sys
import time
from dataclasses import replace
from datetime import date, datetime, timezone

from agents.alert import AlertAgent
from agents.analyst import AnalystAgent
from agents.budget import BudgetAgent
from agents.entry import EntryAgent
from agents.exit import ExitAgent
from agents.earnings import EarningsAgent
from agents.insider import InsiderAgent
from agents.journal import JournalAgent
from agents.news import NewsAgent
from agents.regime import RegimeAgent
from agents.sector import SectorAgent
from agents.scanner import ScannerAgent
from analyst import claude_available
from broker import PaperBroker
from config import CONFIG
from market import fetch_closes, market_open, sp500_symbols
from risk import RiskManager
from notify import notify
from strategy import compute, ranked_candidates, snapshot


def live_config(cfg):
    """BOT_MODE=live ise küçük hesaba göre ayar: tek pozisyon, tam hisse, limitler sermayeyle orantılı."""
    if os.environ.get("BOT_MODE") != "live":
        return cfg
    if os.environ.get("LIVE_TRADING_CONFIRMED") != "yes":
        raise SystemExit("Canlı mod için LIVE_TRADING_CONFIRMED=yes gerekir.")
    cap = float(os.environ["LIVE_CAPITAL"])
    return replace(cfg, mode="live", starting_capital=cap, max_positions=1, max_position_pct=0.95,
                   min_order_value=1.0, daily_loss_limit=round(cap * 0.05, 2), max_drawdown=round(cap * 0.15, 2),
                   whole_shares=True, state_file="state/live_state.json", log_file="state/live_trades.csv")


def make_broker(cfg):
    if cfg.mode == "live":
        from live_broker import LiveBroker
        return LiveBroker(cfg)
    return PaperBroker(cfg)


def load_data(cfg, period="2y"):
    syms = sp500_symbols()
    syms = syms + [x for x in (cfg.regime_symbol, "^VIX") if x not in syms]
    return compute(fetch_closes(syms, period))


class Team:
    """Ajan ekibi. live=False iken (backtest) internetten veri çeken ajanlar (News, Earnings, Insider, Claude) kapalı."""

    def __init__(self, cfg, risk, live: bool, use_claude: bool = False):
        self.live = live
        self.regime = RegimeAgent(cfg)
        self.scanner = ScannerAgent(cfg)
        self.entry = EntryAgent(cfg)
        self.exit = ExitAgent(cfg, risk)
        self.budget = BudgetAgent(cfg, risk)
        self.journal = JournalAgent(cfg)
        self.sector = SectorAgent(cfg) if live else None
        self.alert = AlertAgent(cfg) if live else None
        self.news = NewsAgent(cfg) if live else None
        self.earnings = EarningsAgent(cfg) if live else None
        self.insider = InsiderAgent(cfg) if live else None
        self.analyst = AnalystAgent(cfg, use_claude) if live else None
        self.activity = {}       # panel için: ajan -> (durum, çıktı)

    def act(self, agent: str, status: str, output: str):
        if self.live:
            self.activity[agent] = {"status": status, "output": output[:400]}


def step(cfg, broker, risk, ind, i, ts, team=None, log=print):
    """Bir karar turu. Canlı (kağıt) çalışma ve backtest aynı akışı kullanır."""
    team = team or Team(cfg, risk, live=False)
    st = broker.state
    prices = ind["close"].iloc[i]
    equity = broker.equity(prices)
    risk.new_day(st, ts.date().isoformat(), equity)

    def close(sym, why):
        pos = dict(st["positions"][sym])
        price = float(prices[sym])
        pnl = broker.sell(sym, price, why, ts.isoformat())
        team.journal.record(sym, pos, pnl, why, ts)
        team.act("Broker", "işlem", f"SAT {sym} @ ${price:.2f}, K/Z ${pnl:+.2f}")
        team.act("Journal", "kayıt", f"{sym} kapanışı kaydedildi (K/Z ${pnl:+.2f})")
        log(f"SAT {sym} @ {price:.2f} ({why}) PnL ${pnl:+.2f}")

    # Risk: kill switch -> her şeyi sat ve dur
    if st["halted"] or risk.kill_switch_hit(st, equity):
        for sym in list(st["positions"]):
            close(sym, "Risk ajanı: kill switch")
        if team.live and not st.get("halt_alerted"):
            team.alert.warn("KILL SWITCH", f"Toplam kayıp limiti aşıldı. Değer ${broker.equity(prices):.2f}. Bot durdu.")
            st["halt_alerted"] = True
        team.act("Risk", "uyarı", "KILL SWITCH: bot durdu")
        log(f"KILL SWITCH: değer ${broker.equity(prices):.2f}. Bot durdu, manuel inceleme gerekli.")
        return

    regime = team.regime.run(ind, i)
    candidates, _ = team.scanner.run(ind, i)
    rank_of = {sym: n for n, (sym, _) in enumerate(candidates)}
    if team.live:
        log(f"Regime: {regime['reason']} -> en fazla {regime['cap']} pozisyon")
        team.act("Regime", regime["mode"], f"{regime['reason']} → en fazla {regime['cap']} pozisyon")
        team.act("Scanner", "tamam", f"{len(candidates)} uygun aday. İlk 5: "
                 + ", ".join(f"{s} {m*100:+.0f}%" for s, m in candidates[:5]))
        team.act("Risk", "normal", f"Bugün {st.get('trades_today', 0)} işlem, kill switch kapalı, "
                 f"başlangıca göre ${equity - cfg.starting_capital:+.2f}")
    exits = []

    # Exit
    for sym in list(st["positions"]):
        why = team.exit.check(ind, i, sym, st["positions"][sym], rank_of.get(sym))
        if why:
            close(sym, f"Exit ajanı: {why}")
            exits.append(f"{sym}: {why}")
    team.act("Exit", "satış" if exits else "tamam",
             "; ".join(exits) if exits else f"{len(st['positions'])} pozisyon kontrol edildi, çıkış sinyali yok")

    # News nöbeti: elimizdeki hisselerde kötü haber varsa çık (her turda, sadece tutulan hisseler)
    if team.live:
        team.act("News", "nöbette", f"Eldeki hisseler izleniyor: {', '.join(st['positions']) or 'yok'}")
        for sym in list(st["positions"]):
            why = team.news.watch(sym)
            if why:
                sell, why = team.analyst.confirm_exit(sym, why, team.news.headlines(sym, hours=24))
                team.act("News", "uyarı", f"{sym}: {why}")
                if not sell:
                    log(f"{sym}: News uyarısı, Analyst tut dedi: {why}")
                    continue
                close(sym, f"News ajanı: {why}")
                st.setdefault("news_block", {})[sym] = ts.date().isoformat()

    # Giriş zinciri: Scanner/Entry -> Sector -> Earnings -> News + Insider -> Analyst -> Risk/Budget -> Broker
    cap = regime["cap"]
    shortlist = team.entry.shortlist(candidates, st["positions"], cap, prices,
                                     team.budget.max_per_trade(st, broker.equity(prices)))
    team.act("Entry", "tamam" if len(st["positions"]) < cap else "dolu",
             f"Kısa liste: {', '.join(s for s, _ in shortlist) or 'yok'}" if len(st["positions"]) < cap
             else f"Pozisyonlar dolu ({len(st['positions'])}/{cap}), yeni alım aranmadı")
    looked = 0
    for sym, score in shortlist:
        if len(st["positions"]) >= cap:
            break
        blocked = st.get("news_block", {}).get(sym)
        if blocked and (ts.date() - date.fromisoformat(blocked)).days < 5:
            log(f"{sym}: News ajanı reddetti: {blocked} tarihinde kötü haberle satıldı (5 gün bekleme)")
            continue
        snap = snapshot(ind, i, sym)
        signals = {"opened_at": ts.isoformat(), "regime": regime["mode"], "momentum": round(score, 4)}
        if team.live:
            ok, sec = team.sector.allowed(sym, st["positions"], cap)
            if not ok:
                team.act("Sector", "red", f"{sym}: {sec}")
                log(f"{sym}: Sector ajanı reddetti: {sec}")
                continue
            signals["sector"] = sec
            if looked >= cfg.claude_reviews_per_run + 3:      # pahalı ajanları sınırlı sayıda çalıştır
                break
            looked += 1
            earn = team.earnings.run(sym)
            team.act("Earnings", "red" if earn["blocked"] else "tamam",
                     f"{sym}: bilanço {earn['date'] or 'bilinmiyor'}" + (f" ({earn['days']} gün)" if earn.get("days") is not None else ""))
            if earn["blocked"]:
                log(f"{sym}: Earnings ajanı reddetti: bilanço {earn['date']} ({earn['days']} gün)")
                continue
            news, ins = team.news.run(sym), team.insider.run(sym)
            rev = team.analyst.review(sym, snap, news, ins)
            team.act("News", "tamam", f"{sym}: {len(news['titles'])} başlık, duygu {news['sentiment']:+.2f}"
                     + (f", 🚩 {news['red_flags'][0][:80]}" if news.get("red_flags") else ""))
            team.act("Insider", "tamam", f"{sym}: son 90 günde {ins['buys']} içeriden alım")
            team.act("Analyst", "onay" if rev.approve else "veto",
                     f"{sym} ({rev.by}, güven {rev.confidence:.2f}): {rev.reason}")
            signals.update(news_sentiment=round(news["sentiment"], 2), insider_buys=ins["buys"],
                           analyst_conf=round(rev.confidence, 2), analyst_by=rev.by)
            if not rev.approve:
                log(f"{sym}: Analyst veto ({rev.by}, güven {rev.confidence:.2f}): {rev.reason}")
                continue
            conf, why_a = rev.confidence, f"Analyst ({rev.by}, güven {rev.confidence:.2f}): {rev.reason}"
        else:
            conf, why_a = 0.7, "backtest"
        size, why = team.budget.size(st, broker.equity(prices), conf)
        if size == 0:
            team.act("Budget", "red", f"{sym}: {why}")
            log(f"{sym}: Risk ajanı reddetti: {why}")
            break
        reason = f"Scanner: momentum {score*100:+.0f}% (sıra {rank_of[sym] + 1}) | Mod: {regime['mode']} | {why_a}"
        broker.buy(sym, size, float(prices[sym]), reason, ts.isoformat())
        team.act("Budget", "tamam", f"{sym}: ${size:.2f} ayrıldı (güven {conf:.2f})")
        team.act("Broker", "işlem", f"AL {sym} ${size:.2f} @ ${float(prices[sym]):.2f}")
        if sym in st["positions"]:
            st["positions"][sym]["signals"] = signals
        log(f"AL {sym} ${size:.2f} @ {float(prices[sym]):.2f} | {reason}")


def daily_summary(cfg):
    """Hafta içi 16:00 New York sonrası, günde bir kez gün sonu özeti yazar ve bildirim gönderir."""
    from market import NY
    ny = datetime.now(NY)
    day = ny.date().isoformat()
    path = "state/daily_summary.csv"
    if ny.weekday() >= 5 or ny.hour < 16:
        return
    if os.path.exists(path) and any(line.startswith(day) for line in open(path)):
        return
    b = PaperBroker(cfg)
    if not b.state.get("day"):
        return
    closes = load_data(cfg, period="1y")["close"].iloc[-1]
    eq = b.equity(closes)
    day_pnl = eq - b.state.get("day_start_equity", eq)
    total = eq - cfg.starting_capital
    trades = 0
    if os.path.exists(cfg.log_file):
        trades = sum(1 for line in open(cfg.log_file) if line.startswith(day))
    pos = ", ".join(f"{s} ({(float(closes[s]) / p['entry'] - 1) * 100:+.1f}%)" for s, p in b.state["positions"].items()) or "yok"
    new = not os.path.exists(path)
    with open(path, "a") as f:
        if new:
            f.write("date,equity,day_pnl,total_pnl,trades,positions\n")
        f.write(f"{day},{eq:.2f},{day_pnl:.2f},{total:.2f},{trades},\"{pos}\"\n")
    notify("Gün sonu özeti", f"Değer ${eq:.2f} | Bugün ${day_pnl:+.2f} | Toplam ${total:+.2f} | {trades} işlem | Pozisyonlar: {pos}")
    if ny.weekday() == 4:                       # Cuma: Journal ajanının haftalık raporu
        rep = JournalAgent(cfg).weekly_report()
        if rep:
            notify("📒 Haftalık sinyal raporu", rep)


def run_once(cfg=None):
    cfg = cfg or live_config(CONFIG)
    now = datetime.now(timezone.utc)
    if not market_open():
        print(f"[{now:%Y-%m-%d %H:%M} UTC] Borsa (ana seans) kapalı, işlem yok.", flush=True)
        try:
            daily_summary(cfg)
        except Exception as e:
            print(f"Gün sonu özeti yazılamadı: {e}", flush=True)
        try:
            import dashboard
            dashboard.write(cfg, PaperBroker(cfg).state, market="kapalı")
        except Exception as e:
            print(f"Panel yazılamadı: {e}", flush=True)
        return
    broker, risk = make_broker(cfg), RiskManager(cfg)
    try:
        ind = load_data(cfg)
        use_claude = cfg.use_claude and claude_available()
        print(f"[{cfg.mode.upper()}] [{now:%Y-%m-%d %H:%M} UTC] {ind['close'].shape[1]} hisse tarandı | Claude: {'açık' if use_claude else 'kapalı'}")
        team = Team(cfg, risk, live=True, use_claude=use_claude)
        print(f"Ekip: Analyst {'Claude (' + cfg.claude_model + ')' if team.analyst.use_claude else 'kural tabanlı (Claude anahtarı yok)'}", flush=True)
        team.news.held = set(broker.state["positions"])
        step(cfg, broker, risk, ind, len(ind["close"]) - 1, now, team)
        broker.save()
        try:
            from agents import newsroom
            before = len(newsroom._sent())
            moved = newsroom.big_moves(ind, team.news)
            team.news.market_movers()
            team.news.telegram_digest()
            looked = [v[0] for v in team.news.seen.values() if v[0].replace("-", "").isalnum()]
            newsroom.rating_changes(list(broker.state["positions"]) + moved + looked)
            newsroom.earnings_results()
            team.activity["News feed"] = {"status": "tamam",
                                          "output": f"{len(newsroom._sent()) - before} yeni kart gönderildi"
                                                    + (f" (büyük hareket: {', '.join(moved)})" if moved else "")}
        except Exception as e:
            print(f"Haber özeti gönderilemedi: {type(e).__name__}: {e}", flush=True)
        try:
            import dashboard
            dashboard.write(cfg, broker.state, ind["close"].iloc[-1], team.activity)
        except Exception as e:
            print(f"Panel yazılamadı: {e}", flush=True)
        print(f"Toplam değer: ${broker.equity(ind['close'].iloc[-1]):.2f} (başlangıç ${cfg.starting_capital:.2f})", flush=True)
    finally:
        if hasattr(broker, "close"):
            broker.close()


def backtest(cfg=CONFIG, ind=None, start=200):
    """Claude kullanılmaz. Not: bugünkü S&P 500 listesi kullanıldığı için sonuçlar
    biraz iyimser olabilir (endeksten çıkan zayıf hisseler listede yok)."""
    cfg = replace(cfg, state_file="state/backtest_state.json", log_file="state/backtest_trades.csv")
    for f in (cfg.state_file, cfg.log_file):
        if os.path.exists(f):
            os.remove(f)
    ind = ind or load_data(cfg)
    broker, risk = PaperBroker(cfg), RiskManager(cfg)
    closes = ind["close"]
    for i in range(start, len(closes)):
        step(cfg, broker, risk, ind, i, closes.index[i].to_pydatetime(), log=lambda *_: None)
        if broker.state["halted"]:
            break
    import csv
    with open(cfg.log_file) if os.path.exists(cfg.log_file) else open(os.devnull) as f:
        sells = [r for r in csv.DictReader(f) if r.get("side") == "SELL"]
    wins = sum(float(r["pnl"]) > 0 for r in sells)
    final = broker.equity(closes.iloc[-1])
    spy = cfg.starting_capital * closes[cfg.regime_symbol].iloc[-1] / closes[cfg.regime_symbol].iloc[start]
    days = len(closes) - start
    print(f"Backtest {days} işlem günü, {closes.shape[1]} hisse | kapanan işlem: {len(sells)} (kazanan {wins})")
    print(f"Bot: ${final:.2f}  |  SPY al-tut: ${spy:.2f}  |  Kill switch: {broker.state['halted']}")
    print(f"Açık pozisyonlar: {', '.join(broker.state['positions']) or 'yok'}")
    return final, spy


def scan(cfg=CONFIG, top=10):
    ind = load_data(cfg)
    i = len(ind["close"]) - 1
    ranked = ranked_candidates(ind, i, cfg.regime_symbol)
    spy = snapshot(ind, i, cfg.regime_symbol)
    bull = spy['close'] > spy['sma200']
    print(f"SPY {spy['close']:.2f} | 200 günlük ort. {spy['sma200']:.2f} | piyasa {'YUKARI' if bull else 'AŞAĞI'} | "
          f"en fazla {cfg.max_positions if bull else cfg.bear_max_positions} pozisyon")
    for n, (sym, score) in enumerate(ranked[:top], 1):
        s = snapshot(ind, i, sym)
        print(f"{n:2}. {sym:6} {s['close']:9.2f}  momentum {score*100:+6.1f}%  RSI {s['rsi']:.0f}")


def status(cfg=None):
    cfg = cfg or live_config(CONFIG)
    b = PaperBroker(cfg)   # sadece kayıtlı durumu okur, IBKR'ye bağlanmaz
    print(f"Nakit: ${b.state['cash']:.2f}")
    for sym, p in b.state["positions"].items():
        print(f"{sym}: {p['qty']:.6f} adet @ {p['entry']:.2f} (maliyet ${p['cost']:.2f})")
    print(f"Durdu mu: {b.state['halted']}")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    cmd = sys.argv[1] if len(sys.argv) > 1 else "once"
    if cmd == "loop":
        while True:
            try:
                run_once()
            except Exception as e:
                print(f"Hata: {e}; bir sonraki turda tekrar denenecek.", flush=True)
            time.sleep(CONFIG.check_minutes * 60)
    else:
        def telegram_test():
            from notify import send_telegram
            ok = send_telegram("✅ Bot bağlantısı çalışıyor. Her alım ve satımda buraya mesaj gelecek.")
            print("Telegram testi:", "gönderildi" if ok else "GÖNDERİLEMEDİ")
        def demo():
            """Bakiyeye ve trades.csv'ye dokunmadan örnek alım/satım mesajı gönderir (python bot.py demo AAPL)."""
            from market import fetch_closes
            os.environ["NOTIFY_PREFIX"] = "🧪 TEST — "
            sym = sys.argv[2].upper() if len(sys.argv) > 2 else "NVDA"
            price = float(fetch_closes([sym], "5d").iloc[-1, 0])
            cfg = replace(CONFIG, state_file="/tmp/demo_state.json", log_file="/tmp/demo_trades.csv")
            b = PaperBroker(cfg)
            b.buy(sym, 57.0, price, "Örnek mesaj, gerçek işlem değil")
            b.sell(sym, price * 0.98, "Örnek mesaj, gerçek işlem değil")
        def claude_test():
            """Claude analistini en güçlü adayla bir kez dener (işlem yapmaz)."""
            cfg = CONFIG
            ind = load_data(cfg)
            i = len(ind["close"]) - 1
            team = Team(cfg, RiskManager(cfg), live=True, use_claude=True)
            print("Claude açık mı:", team.analyst.use_claude, "| model:", cfg.claude_model)
            cands, _ = team.scanner.run(ind, i)
            sym = cands[0][0]
            news, ins = team.news.run(sym), team.insider.run(sym)
            print(f"{sym} başlıklar: {news['titles'][:3]} | duygu {news['sentiment']:+.2f} | insider {ins['buys']}")
            r = team.analyst.review(sym, snapshot(ind, i, sym), news, ins)
            print(f"Karar ({r.by}): {'AL' if r.approve else 'ALMA'}, güven {r.confidence:.2f} — {r.reason}")
            from notify import send_telegram
            send_telegram(f"🧪 Claude analist testi ({cfg.claude_model})\n{sym}: {'AL' if r.approve else 'ALMA'}, "
                          f"güven {r.confidence:.2f}\n{r.reason}\n(İşlem yapılmadı)")
        def news_now():
            """Elimizdeki hisseler + en güçlü 5 adayın haberlerini Telegram'a gönderir (işlem yapmaz)."""
            cfg = CONFIG
            ind = load_data(cfg)
            team = Team(cfg, RiskManager(cfg), live=True)
            held = list(PaperBroker(cfg).state["positions"])
            team.news.held = set(held)
            cands, _ = team.scanner.run(ind, len(ind["close"]) - 1)
            for sym in held + [s for s, _ in cands[:5] if s not in held]:
                team.news.run(sym)
            team.news.market_movers()
            print(f"{len(team.news.seen)} başlık okundu", flush=True)
            team.news.telegram_digest()
        def brief():
            """09:00 ET sabah özeti (News grubuna)."""
            from agents import newsroom
            from agents.analyst import AnalystAgent
            from analyst import claude_available
            newsroom.morning_brief(AnalystAgent(CONFIG, claude_available()))
            newsroom.earnings_results()
            import dashboard
            dashboard.write(CONFIG, PaperBroker(CONFIG).state,
                            activity={"Morning brief": {"status": "gönderildi", "output": "Sabah özeti News grubuna gönderildi"}},
                            market="açılış öncesi")
        {"once": run_once, "claude": claude_test, "news": news_now, "brief": brief, "backtest": backtest, "status": status, "scan": scan,
         "telegram": telegram_test, "demo": demo}.get(cmd, lambda: print(__doc__))()
