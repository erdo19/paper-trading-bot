"""8. Broker ajanı: emirleri uygular. Kağıt modunda sanal, canlıda (ileride) IBKR."""


def make_broker(cfg):
    if cfg.mode == "live":
        from live_broker import LiveBroker
        return LiveBroker(cfg)
    from broker import PaperBroker
    return PaperBroker(cfg)
