"""Claude analizi: teknik sinyali internetteki güncel haberlerle birlikte değerlendirir.

Claude sadece alımları VETO edebilir ya da onaylar; satışları (stop-loss vb.) engelleyemez.
Herhangi bir hata olursa güvenli tarafta kalır: alım yapılmaz.
"""
import os
from typing import Literal

from pydantic import BaseModel

SYSTEM = (
    "You are a cautious US-stock swing-trading analyst reviewing a signal for a small "
    "$300 paper-trading account. Search the web for news from the last 48 hours "
    "about the company and the overall US market (earnings dates, guidance, Fed/macro events, sector news). "
    "Approve a BUY only if the technical setup and the news both support it. "
    "When in doubt, choose HOLD. Keep the reason to two sentences."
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
