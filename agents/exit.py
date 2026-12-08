"""4. Exit ajanı: stop-loss, iz süren stop, trend kırılması ve momentum kaybını kontrol eder."""
from strategy import should_exit


class ExitAgent:
    def __init__(self, cfg, risk):
        self.cfg = cfg
        self.risk = risk

    def check(self, ind, i, sym: str, pos: dict, rank: int | None) -> str | None:
        price = float(ind["close"][sym].iloc[i])
        return self.risk.stop_reason(pos, price) or should_exit(ind, i, sym, rank, self.cfg.keep_top)
