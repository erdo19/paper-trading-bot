"""7. Budget ajanı: pozisyon büyüklüğünü belirler. Analyst ne kadar eminse o kadar büyük (en fazla limit)."""


class BudgetAgent:
    def __init__(self, cfg, risk):
        self.cfg = cfg
        self.risk = risk

    def max_per_trade(self, state: dict, equity: float) -> float:
        return min(equity * self.cfg.max_position_pct, state["cash"])

    def size(self, state: dict, equity: float, confidence: float) -> tuple[float, str]:
        base, why = self.risk.buy_size(state, equity)
        if base == 0:
            return 0, why
        scale = 0.6 + 0.4 * max(0.0, min(1.0, confidence))     # güven 0 -> %60, güven 1 -> %100
        size = round(base * scale, 2)
        if size < self.cfg.min_order_value:
            return 0, "boyut minimumun altında"
        return size, "ok"
