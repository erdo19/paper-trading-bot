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

Her saat çalışan ucuz ajanlar: Regime, Scanner, Exit, Risk, Journal. Pahalı/yavaş ajanlar
(Sector, Earnings, News, Insider, Analyst) yalnızca kısa listedeki birkaç aday için çalışır.

| Ajan | Görev | Ne zaman |
|---|---|---|
| Regime | SPY 200 gün ort. + VIX ile mod (saldırı/normal/savunma/kriz) ve pozisyon sayısı | her tur |
| Scanner | S&P 500 momentum taraması | her tur |
| Exit | Stop, iz süren stop, trend kırılması | her tur |
| Risk | Kayıp limitleri, kill switch | her tur |
| Entry + Budget | Kısa liste ve pozisyon büyüklüğü (ücretsiz hesap adımları) | alım varsa |
| Sector | Aynı sektörde yığılmayı engeller | kısa liste |
| Earnings | Bilançoya 3 gün kala almaz | kısa liste |
| News | Yahoo başlıkları, duygu puanı, ciddi olay taraması; eldeki hisselerde kötü haberde satış | kısa liste + eldeki hisseler, her tur |
| Insider | Son 90 günde şirket içi alımlar (SEC Form 4, ücretsiz) | kısa liste |
| Analyst | Onay/veto (Claude ya da kural) — `ANTHROPIC_API_KEY` isteğe bağlı | kısa liste |
| Broker / Alert | Kağıt işlem + Telegram | işlemde |
| Journal | Her satışı sinyalleriyle kaydeder, Cuma haftalık rapor | satışta |
| Timemachine | Backtest (`python bot.py backtest`) | sadece istenince |

Pelosi ajanı çıkarıldı: veri ücretli (Quiver) ve kongre işlemleri 45 güne kadar geç bildiriliyor. Yerini Insider aldı.

Anahtarlar GitHub → Settings → Secrets and variables → Actions altına eklenir.
