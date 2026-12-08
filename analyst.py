"""Claude analizi: teknik sinyali internetteki güncel haberlerle birlikte değerlendirir.

Claude sadece alımları VETO edebilir ya da onaylar; satışları (stop-loss vb.) engelleyemez.
Herhangi bir hata olursa güvenli tarafta kalır: alım yapılmaz.
"""
import os
from typing import Literal

from pydantic import BaseModel

SYSTEM = (
    "You are a cautious US-stock swing-trading analyst reviewing a momentum signal for a small "
    "$300 paper-trading account. Before deciding, you MUST call the web_search tool at least once to check "
    "the company's news from the last few days and its next earnings date. "
    "A lack of news is neutral, not a reason to reject. A strong momentum stock that is extended above its "
    "50-day average is normal for this strategy; reject only for concrete risks (bad news, earnings within days, "
    "RSI above 75, broken trend, major macro event). Keep the reason to two sentences."
)


class Verdict(BaseModel):
    action: Literal["BUY", "HOLD"]
    confidence: float  # 0..1
    reason: str


def claude_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def review_buy(pair: str, ind: dict, model: str) -> Verdict:
    try:
        import anthropic
        client = anthropic.Anthropic()
        prompt = (
            f"Ticker: {pair}. Daily indicators (mom = 6-month return excluding last month):\n"
            + "\n".join(f"- {k}: {v:.2f}" for k, v in ind.items())
            + "\nThe momentum strategy ranks it among the strongest S&P 500 stocks and says BUY. Should the bot buy now?"
        )
        resp = client.beta.messages.parse(
            model=model,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            tools=[{"type": "web_search_20260318", "name": "web_search", "max_uses": 3}],
            messages=[{"role": "user", "content": prompt}],
            output_format=Verdict,
        )
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            return Verdict(action="HOLD", confidence=0.0, reason="Claude yanıt vermedi; güvenli tarafta kalındı.")
        return resp.parsed_output
    except Exception as e:  # ağ, API, parse hatası -> alım yok
        return Verdict(action="HOLD", confidence=0.0, reason=f"Claude analizi başarısız: {type(e).__name__}")
