"""Risk yöneticisi. Strateji ya da Claude ne derse desin bu kurallar son sözü söyler."""


class RiskManager:
    def __init__(self, cfg):
        self.cfg = cfg

    def new_day(self, state: dict, day: str, equity: float):
        if state["day"] != day:
            state["day"] = day
            state["day_start_equity"] = equity
            state["trades_today"] = 0

    def kill_switch_hit(self, state: dict, equity: float) -> bool:
        if self.cfg.starting_capital - equity >= self.cfg.max_drawdown:
            state["halted"] = True
        return state["halted"]

    def stop_reason(self, pos: dict, price: float) -> str | None:
        pos["peak"] = max(pos.get("peak", pos["entry"]), price)
        if price <= pos["entry"] * (1 - self.cfg.stop_loss_pct):
            return f"stop-loss ({(price / pos['entry'] - 1) * 100:.1f}%)"
        if price <= pos["peak"] * (1 - self.cfg.trailing_stop_pct):
            return f"iz süren stop (zirveden {(price / pos['peak'] - 1) * 100:.1f}%)"
        return None

    def buy_size(self, state: dict, equity: float) -> tuple[float, str]:
        if state["halted"]:
            return 0, "kill switch aktif"
        if len(state["positions"]) >= self.cfg.max_positions:
            return 0, "pozisyon sayısı dolu"
        if state["trades_today"] >= self.cfg.max_trades_per_day:
            return 0, "günlük işlem limiti doldu"
        if state["day_start_equity"] - equity >= self.cfg.daily_loss_limit:
            return 0, "günlük kayıp limiti doldu"
        size = min(equity * self.cfg.max_position_pct, state["cash"])
        if size < self.cfg.min_order_value:
            return 0, "boyut minimumun altında"
        return round(size, 2), "ok"
