"""Hisse botu ayarları. 7 günlük aktif kağıt testi: $300 sanal bakiye."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    mode: str = "paper"                      # simülasyon; canlı mod kapalı

    universe: str = "sp500"                  # bütün S&P 500 taranır
    regime_symbol: str = "SPY"               # piyasa yönü göstergesi
    bear_max_positions: int = 2              # SPY 200 günlük ort. altındayken en fazla 2 pozisyon

    starting_capital: float = 300.0          # USD (kağıt hesap, 7 günlük test)

    # --- Portföy ---
    max_positions: int = 5                   # aynı anda en fazla 5 hisse
    max_position_pct: float = 0.19           # hisse başı en fazla %19 (~$57)
    keep_top: int = 25                       # elde tutulan hisse ilk 25'ten düşerse satılır

    # --- Risk limitleri ---
    stop_loss_pct: float = 0.08              # alış fiyatından %8 düşerse sat
    trailing_stop_pct: float = 0.12          # görülen en yüksek fiyattan %12 düşerse sat
    daily_loss_limit: float = 9.0            # gün içinde $9 (%3) kayıp -> o gün alım yok
    max_drawdown: float = 45.0               # toplam $45 (%15) kayıp -> her şeyi sat, bot durur
    max_trades_per_day: int = 6
    min_order_value: float = 10.0

    # --- Maliyet (IBKR Pro tiered ~$0.35/emir) ---
    fee_per_order: float = 0.35
    fee_pct: float = 0.0
    slippage_pct: float = 0.0005

    # --- Claude analizi ---
    use_claude: bool = True                  # ANTHROPIC_API_KEY yoksa otomatik kapanır
    claude_model: str = "claude-sonnet-5-5"   # $5 kredi için ucuz ve yeterli
    claude_min_confidence: float = 0.6
    claude_reviews_per_run: int = 3          # tur başına en fazla 3 aday incelenir (maliyet)
    claude_daily_budget: float = 0.40        # günlük Claude harcama sınırı ($)
    claude_total_budget: float = 4.00        # toplam sınır ($5 kredinin altında)

    # --- Canlı (IBKR) ---
    ibkr_port: int = 4001                    # IB Gateway canlı portu
    ibkr_client_id: int = 7
    limit_buffer_pct: float = 0.005          # limit emir, son fiyatın %0.5 ötesi
    whole_shares: bool = False               # canlıda True (TFSA'da kesirli hisse yok)

    check_minutes: int = 60
    state_file: str = "state/paper_state.json"
    log_file: str = "state/trades.csv"


CONFIG = Config()
