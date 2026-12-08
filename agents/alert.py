"""9. Alert ajanı: Telegram (ve Mac) bildirimleri. İşlem mesajlarını broker kaydı tetikler;
bu ajan ek uyarıları gönderir (kill switch, günlük özet, hata)."""
from notify import notify


class AlertAgent:
    def __init__(self, cfg):
        self.cfg = cfg

    def warn(self, title: str, message: str):
        notify(f"⚠️ {title}", message)

    def info(self, title: str, message: str):
        notify(title, message)
