"""Trader ajan ekibi. Her ajan tek bir işten sorumlu; bot.py (orkestra şefi) onları sırayla çalıştırır.

1 scanner   - S&P 500'ü tarar, momentum sıralaması çıkarır
2 news      - adayların son haber başlıklarını okur, duygu puanı verir
3 entry     - hangi adayların alım için değerlendirileceğini seçer
4 exit      - açık pozisyonların çıkış koşullarını kontrol eder
5 timemachine - stratejiyi geçmiş veride test eder (backtest)
6 risk      - kayıp limitleri ve kill switch (son söz onda)
7 budget    - pozisyon büyüklüğünü belirler
8 broker    - emirleri uygular (kağıt / ileride IBKR)
9 alert     - Telegram ve diğer bildirimler
10 analyst  - tüm sinyalleri birleştirip onay/veto verir (Claude anahtarı varsa Claude)
11 pelosi   - Kongre üyelerinin hisse alımlarını takip eder (QUIVER_API_KEY gerekir)
"""
