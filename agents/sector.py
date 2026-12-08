"""Sector ajanı: aynı sektörde yığılmayı önler. En fazla 3 pozisyonlu modlarda sektör başına 1,
daha geniş modlarda 2 hisse. Sektör bilgisi S&P 500 listesinden (ücretsiz, önbellekte)."""
from market import sector_map


class SectorAgent:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sectors = sector_map()

    def of(self, sym: str) -> str:
        return self.sectors.get(sym, "Bilinmiyor")

    def allowed(self, sym: str, positions: dict, cap: int) -> tuple[bool, str]:
        limit = 1 if cap <= 3 else 2
        sec = self.of(sym)
        held = [s for s in positions if self.of(s) == sec]
        if sec != "Bilinmiyor" and len(held) >= limit:
            return False, f"{sec} sektöründe zaten {', '.join(held)} var (limit {limit})"
        return True, sec
