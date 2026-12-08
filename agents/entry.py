"""3. Entry ajanı: Scanner'ın listesinden alım için değerlendirilecek adayları seçer."""


class EntryAgent:
    def __init__(self, cfg):
        self.cfg = cfg

    def shortlist(self, candidates, positions: dict, cap: int, prices, budget_per_trade: float):
        """Boş pozisyon sayısı kadar, elde olmayan, en güçlü adaylar (biraz yedekle)."""
        free = cap - len(positions)
        if free <= 0:
            return []
        out = []
        for sym, score in candidates[: self.cfg.keep_top]:
            if sym in positions:
                continue
            if self.cfg.whole_shares and float(prices[sym]) * (1 + self.cfg.limit_buffer_pct) > budget_per_trade:
                continue
            out.append((sym, score))
            if len(out) >= free + 3:        # veto olursa yedekler
                break
        return out
