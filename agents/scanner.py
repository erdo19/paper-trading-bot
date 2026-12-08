"""1. Scanner ajanı: S&P 500'ü tarar, trendi yukarı olan hisseleri momentuma göre sıralar."""
from strategy import market_bull, ranked_candidates


class ScannerAgent:
    def __init__(self, cfg):
        self.cfg = cfg

    def run(self, ind, i):
        """(adaylar [(hisse, skor)], piyasa yukarı mı) döndürür."""
        return ranked_candidates(ind, i, self.cfg.regime_symbol), market_bull(ind, i, self.cfg.regime_symbol)
