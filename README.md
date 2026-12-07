# S&P 500 momentum botu (kağıt modu, GitHub Actions)

Gerçek para kullanmaz. $300 sanal bakiye ile S&P 500 hisselerinde işlem yapar.
Borsa açıkken saatte bir (09:35-15:35 New York) ve 16:15'te gün sonu özeti için GitHub Actions'ta çalışır.

- İşlemler: `state/trades.csv`
- Gün sonu özetleri: `state/daily_summary.csv`
- Bakiye ve pozisyonlar: `state/paper_state.json`
- Çalışma kaydı: `state/bot.log`

Elle çalıştırmak için: Actions sekmesi → paper-bot → Run workflow.
Ayarlar ve risk limitleri: `config.py`.
