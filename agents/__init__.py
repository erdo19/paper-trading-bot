"""Trader ajan ekibi. Her ajan tek bir işten sorumlu; bot.py (orkestra şefi) onları sırayla çalıştırır.
Pahalı/yavaş ajanlar (News, Earnings, Insider, Analyst) sadece kısa listedeki birkaç aday için çalışır.

Regime    - VIX + SPY trendi -> saldırı/normal/savunma/kriz modu ve pozisyon sayısı
Scanner   - S&P 500 momentum taraması (Entry: kısa liste)
Sector    - aynı sektörde yığılmayı sınırlar
Earnings  - bilançoya 3 gün kala alım yok
News      - Yahoo Finance başlıkları + duygu puanı
Insider   - şirket yöneticilerinin son 90 gündeki alımları (SEC Form 4)
Analyst   - tüm sinyalleri birleştirip onay/veto (ANTHROPIC_API_KEY varsa Claude)
Risk      - kayıp limitleri, kill switch, pozisyon büyüklüğü (Budget)
Exit      - stop-loss, iz süren stop, trend kırılması
Broker    - kağıt (ileride IBKR)
Alert     - Telegram
Journal   - kapanan işlemleri sinyalleriyle kaydeder, haftalık rapor
Timemachine - backtest (sadece elle: python bot.py backtest)
"""
