"""10. Analyst ajanı: Scanner, News ve Insider ajanlarının çıktısını birleştirip alımı onaylar ya da veto eder.
ANTHROPIC_API_KEY varsa Claude internetten de araştırır; yoksa kural tabanlı karar verir.
Analyst sadece ALIMLARI veto edebilir; satışlara (stoplara) karışamaz."""
import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from analyst import Verdict, claude_available

SPEND_FILE = "state/claude_spend.json"
PRICE_IN, PRICE_OUT = 2.0, 10.0          # claude-sonnet-5-5, $ / milyon token
EXIT_SYSTEM = ("You are a careful risk manager for a small US-stock paper-trading account. Judge whether flagged "
               "headlines are genuinely material negative news. When the headline is routine, already priced in "
               "or unrelated, answer HOLD. Keep the reason to one sentence.")


class ExitVerdict(BaseModel):
    action: Literal["SELL", "HOLD"]
    reason: str


def _today() -> str:
    return datetime.now(ZoneInfo("America/New_York")).date().isoformat()


@dataclass
class Review:
    approve: bool
    confidence: float
    reason: str
    by: str          # "claude" ya da "kural"


class AnalystAgent:
    def __init__(self, cfg, use_claude: bool):
        self.cfg = cfg
        self.use_claude = use_claude and claude_available()

    def rules(self, snap: dict, news: dict, insider: dict) -> Review:
        s = news.get("sentiment", 0.0)
        conf = 0.6 + 0.25 * s + (0.1 if insider.get("buys") else 0.0)
        if snap["rsi"] > 72:
            conf -= 0.1
        conf = max(0.0, min(1.0, conf))
        if news.get("red_flags"):
            return Review(False, 0.0, f"ciddi haber: {news['red_flags'][0][:120]}", "kural")
        if s <= -0.3:
            return Review(False, conf, f"haberler olumsuz (duygu {s:+.2f})", "kural")
        bits = [f"momentum {snap['mom']*100:+.0f}%", f"haber duygusu {s:+.2f}"]
        if insider.get("buys"):
            bits.append(f"şirket içi alım: {insider['buys']} işlem (${insider['value']:,.0f})")
        return Review(conf >= self.cfg.claude_min_confidence, conf, ", ".join(bits), "kural")

    # ---- Claude: bütçe kontrollü ----
    def _spend(self) -> dict:
        try:
            return json.load(open(SPEND_FILE))
        except (OSError, ValueError):
            return {"total": 0.0, "days": {}, "cache": {}}

    def budget_left(self) -> bool:
        sp, today = self._spend(), _today()
        return (sp["total"] < self.cfg.claude_total_budget
                and sp["days"].get(today, 0.0) < self.cfg.claude_daily_budget)

    def _call(self, system: str, prompt: str, fmt, searches: int):
        import anthropic
        kw = {"tools": [{"type": "web_search_20260318", "name": "web_search", "max_uses": searches}]} if searches else {}
        resp = anthropic.Anthropic().beta.messages.parse(
            model=self.cfg.claude_model, max_tokens=8000, system=system,
            output_config={"effort": "medium"},
            messages=[{"role": "user", "content": prompt}], output_format=fmt, **kw,
        )
        u = resp.usage
        n_search = getattr(getattr(u, "server_tool_use", None), "web_search_requests", 0) or 0
        cost = (u.input_tokens + (u.cache_creation_input_tokens or 0)) * PRICE_IN / 1e6 \
            + (u.cache_read_input_tokens or 0) * PRICE_IN * 0.05 / 1e6 + u.output_tokens * PRICE_OUT / 1e6 + n_search * 0.01
        sp, today = self._spend(), _today()
        sp["total"] = round(sp["total"] + cost, 4)
        sp["days"][today] = round(sp["days"].get(today, 0.0) + cost, 4)
        os.makedirs(os.path.dirname(SPEND_FILE), exist_ok=True)
        json.dump(sp, open(SPEND_FILE, "w"), indent=1)
        print(f"Claude maliyeti ${cost:.3f}, {n_search} web araması (bugün ${sp['days'][today]:.2f}, toplam ${sp['total']:.2f})", flush=True)
        if searches and not n_search:
            kinds = [getattr(b, "type", "?") for b in resp.content]
            print(f"Uyarı: web araması yapılmadı. stop={resp.stop_reason} bloklar={kinds}", flush=True)
            for blk in resp.content:
                if getattr(blk, "type", "") == "web_search_tool_result":
                    print("Arama sonucu:", str(getattr(blk, "content", ""))[:300], flush=True)
        self.last_searches = n_search
        if resp.stop_reason == "refusal":
            return None
        return resp.parsed_output

    def claude(self, sym: str, snap: dict, news: dict, insider: dict) -> Review:
        from analyst import SYSTEM
        sp, key = self._spend(), f"{_today()}:{sym}"
        if key in sp.get("cache", {}):                      # aynı gün aynı hisse için tekrar ödeme yapma
            c = sp["cache"][key]
            return Review(c["ok"], c["conf"], c["reason"] + " (bugünkü Claude kararı)", "claude")
        if not self.budget_left():
            r = self.rules(snap, news, insider)
            r.reason += " (Claude bütçesi doldu)"
            return r
        prompt = (
            f"Ticker: {sym}. Daily indicators (mom = 6-month return excluding last month):\n"
            + "\n".join(f"- {k}: {v:.2f}" for k, v in snap.items())
            + "\nRecent headlines (Yahoo Finance, last 48h):\n"
            + ("\n".join(f"- {t}" for t in news.get("titles", [])) or "- none")
            + (f"\nRed-flag headlines: {news['red_flags']}" if news.get("red_flags") else "")
            + (f"\nCompany insiders bought shares in the last 90 days: {insider['buys']} purchases, ${insider['value']:,.0f}"
               if insider.get("buys") else "\nNo insider purchases in the last 90 days.")
            + "\nThe momentum scanner ranks it among the strongest S&P 500 stocks. Read the headlines in context. "
              "Should the bot buy now?"
        )
        try:
            v = self._call(SYSTEM, prompt, Verdict, searches=2)
            if v is None:
                return Review(False, 0.0, "Claude yanıt vermedi", "claude")
            ok = v.action == "BUY" and v.confidence >= self.cfg.claude_min_confidence
            sp = self._spend()
            sp.setdefault("cache", {})[key] = {"ok": ok, "conf": float(v.confidence), "reason": v.reason}
            sp["cache"] = {k: x for k, x in sp["cache"].items() if k.startswith(_today())}
            json.dump(sp, open(SPEND_FILE, "w"), indent=1)
            return Review(ok, float(v.confidence), v.reason, "claude")
        except Exception as e:
            r = self.rules(snap, news, insider)
            r.reason += f" (Claude hatası: {type(e).__name__})"
            return r

    def confirm_exit(self, sym: str, why: str, titles: list[str]) -> tuple[bool, str]:
        """News ajanı eldeki hisse için kötü haber bulduğunda: Claude başlıkları bağlamıyla okuyup SAT/TUT der.
        Claude yoksa, bütçe dolduysa ya da hata olursa kural kararı (sat) geçerli."""
        if not (self.use_claude and self.budget_left()):
            return True, why
        prompt = (f"We hold {sym} in a small swing-trading paper account. A keyword filter flagged: {why}\n"
                  "Headlines from the last 24h:\n" + ("\n".join(f"- {t}" for t in titles) or "- none")
                  + "\nIs this genuinely bad, material news for the stock (sell now), or a false alarm (hold)?")
        try:
            v = self._call(EXIT_SYSTEM, prompt, ExitVerdict, searches=1)
            if v is None:
                return True, why
            return v.action == "SELL", f"Claude: {v.reason}"
        except Exception as e:
            return True, why + f" (Claude hatası: {type(e).__name__})"

    def review(self, sym: str, snap: dict, news: dict, insider: dict) -> Review:
        return self.claude(sym, snap, news, insider) if self.use_claude else self.rules(snap, news, insider)
