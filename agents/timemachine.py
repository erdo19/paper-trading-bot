"""5. Timemachine ajanı: aynı kuralları geçmiş veride çalıştırır (backtest).
Haber, Claude ve Kongre verisi geçmiş için olmadığından sadece Scanner/Entry/Exit/Risk/Budget test edilir."""


def run(cfg=None):
    from bot import backtest
    return backtest(cfg) if cfg else backtest()
