"""10. Analyst ajanı: Scanner, News ve Insider ajanlarının çıktısını birleştirip alımı onaylar ya da veto eder.
ANTHROPIC_API_KEY varsa Claude internetten de araştırır; yoksa kural tabanlı karar verir.
Analyst sadece ALIMLARI veto edebilir; satışlara (stoplara) karışamaz."""
from dataclasses import dataclass

from analyst import Verdict, claude_available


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

    def claude(self, sym: str, snap: dict, news: dict, insider: dict) -> Review:
        import anthropic
        from analyst import SYSTEM
        prompt = (
            f"Ticker: {sym}. Daily indicators (mom = 6-month return excluding last month):\n"
            + "\n".join(f"- {k}: {v:.2f}" for k, v in snap.items())
            + "\nRecent headlines (Yahoo Finance, last 48h):\n"
            + ("\n".join(f"- {t}" for t in news.get("titles", [])) or "- none")
            + f"\nHeadline sentiment score: {news.get('sentiment', 0):+.2f}"
            + (f"\nRed-flag headlines: {news['red_flags']}" if news.get("red_flags") else "")
            + (f"\nCompany insiders bought shares in the last 90 days: {insider['buys']} purchases, ${insider['value']:,.0f}"
               if insider.get("buys") else "\nNo insider purchases in the last 90 days.")
            + "\nThe momentum scanner ranks it among the strongest S&P 500 stocks. Should the bot buy now?"
        )
        try:
            resp = anthropic.Anthropic().beta.messages.parse(
                model=self.cfg.claude_model, max_tokens=16000, system=SYSTEM,
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                tools=[{"type": "web_search_20260318", "name": "web_search", "max_uses": 3}],
                messages=[{"role": "user", "content": prompt}], output_format=Verdict,
            )
            v = resp.parsed_output
            if resp.stop_reason == "refusal" or v is None:
                return Review(False, 0.0, "Claude yanıt vermedi", "claude")
            ok = v.action == "BUY" and v.confidence >= self.cfg.claude_min_confidence
            return Review(ok, float(v.confidence), v.reason, "claude")
        except Exception as e:
            r = self.rules(snap, news, insider)
            r.reason += f" (Claude hatası: {type(e).__name__})"
            return r

    def review(self, sym: str, snap: dict, news: dict, insider: dict) -> Review:
        return self.claude(sym, snap, news, insider) if self.use_claude else self.rules(snap, news, insider)
