# S&P 500 momentum botu (kağıt modu, GitHub Actions)

Gerçek para kullanmaz. $300 sanal bakiye ile S&P 500 hisselerinde işlem yapar.
Borsa açıkken saatte bir (09:35-15:35 New York) ve 16:15'te gün sonu özeti için GitHub Actions'ta çalışır.

- İşlemler: `state/trades.csv`
- Gün sonu özetleri: `state/daily_summary.csv`
- Bakiye ve pozisyonlar: `state/paper_state.json`
- Çalışma kaydı: `state/bot.log`

Elle çalıştırmak için: Actions sekmesi → paper-bot → Run workflow.
Ayarlar ve risk limitleri: `config.py`.

## Ajan ekibi (`agents/`)

| # | Ajan | Görev | Anahtar |
|---|---|---|---|
| 1 | Scanner | S&P 500 momentum taraması | - |
| 2 | News | Yahoo Finance başlıkları + duygu puanı | - |
| 3 | Entry | Değerlendirilecek adayları seçer | - |
| 4 | Exit | Stop, iz süren stop, trend kırılması | - |
| 5 | Timemachine | Backtest (`python bot.py backtest`) | - |
| 6 | Risk | Kayıp limitleri, kill switch | - |
| 7 | Budget | Pozisyon büyüklüğü (Analyst güvenine göre) | - |
| 8 | Broker | Kağıt (ileride IBKR) | - |
| 9 | Alert | Telegram | `TELEGRAM_BOT_TOKEN` |
| 10 | Analyst | Onay/veto (Claude ya da kural) | `ANTHROPIC_API_KEY` (isteğe bağlı) |
| 11 | Pelosi | Kongre alımları | `QUIVER_API_KEY` (isteğe bağlı, ücretli) |

Anahtarlar GitHub → Settings → Secrets and variables → Actions altına eklenir.
