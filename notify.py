"""İşlem bildirimleri: Telegram (TELEGRAM_BOT_TOKEN varsa) + Mac bildirimi (Mac'te çalışırken)."""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

TG_API = "https://api.telegram.org/bot{token}/{method}"


def _tg(method: str, **params) -> dict:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(TG_API.format(token=token, method=method), data=data, timeout=15) as r:
        return json.load(r)


def telegram_chat_id() -> str | None:
    """TELEGRAM_CHAT_ID yoksa, bota en son yazılan mesajın sohbetini kullanır."""
    if os.environ.get("TELEGRAM_CHAT_ID"):
        return os.environ["TELEGRAM_CHAT_ID"]
    cache = "state/telegram_chat_id"
    if os.path.exists(cache):
        return open(cache).read().strip()
    updates = _tg("getUpdates").get("result", [])
    for u in reversed(updates):
        msg = u.get("message") or u.get("edited_message") or {}
        if msg.get("chat", {}).get("id"):
            chat = str(msg["chat"]["id"])
            os.makedirs("state", exist_ok=True)
            with open(cache, "w") as f:      # Telegram güncellemeleri 24 saatte silinir; kimliği sakla
                f.write(chat)
            return chat
    return None


def send_telegram(text: str) -> bool:
    if not os.environ.get("TELEGRAM_BOT_TOKEN"):
        return False
    try:
        chat = telegram_chat_id()
        if not chat:
            print("Telegram: sohbet bulunamadı. Önce Telegram'da bota /start yazın.", flush=True)
            return False
    except Exception as e:
        print(f"Telegram sohbeti alınamadı: {type(e).__name__}", flush=True)
        return False
    import time
    for attempt in range(3):                      # geçici ağ hatalarına karşı 3 deneme
        try:
            return bool(_tg("sendMessage", chat_id=chat, text=text).get("ok"))
        except Exception as e:
            print(f"Telegram gönderilemedi ({attempt + 1}/3): {type(e).__name__}", flush=True)
            time.sleep(3)
    return False


def news_chat_id() -> str | None:
    """Haber grubu: TELEGRAM_NEWS_CHAT_ID, yoksa botun eklendiği grup/kanal (getUpdates), önbellekte tutulur.
    Bulunamazsa None: haberler işlem sinyallerinin geldiği sohbete GÖNDERİLMEZ."""
    if os.environ.get("TELEGRAM_NEWS_CHAT_ID"):
        return os.environ["TELEGRAM_NEWS_CHAT_ID"]
    cache = "state/telegram_news_chat_id"
    if os.path.exists(cache):
        return open(cache).read().strip() or None
    chat = None
    for u in _tg("getUpdates").get("result", []):
        for key in ("message", "channel_post", "my_chat_member", "chat_member"):
            c = (u.get(key) or {}).get("chat") or {}
            if c.get("type") in ("group", "supergroup", "channel"):
                chat = str(c["id"])
    if chat:
        os.makedirs("state", exist_ok=True)
        open(cache, "w").write(chat)
    return chat


def send_rich(html: str, photo: str = "", news: bool = False) -> bool:
    """Kalın başlıklı (HTML) mesaj; fotoğraf varsa fotoğraflı gönderir, fotoğraf başarısızsa yazıya düşer.
    news=True ise ayrı haber grubuna gider."""
    if not os.environ.get("TELEGRAM_BOT_TOKEN"):
        return False
    try:
        chat = news_chat_id() if news else telegram_chat_id()
    except Exception:
        return False
    if not chat:
        return False
    import time
    for attempt in range(3):
        try:
            if photo:
                try:
                    if _tg("sendPhoto", chat_id=chat, photo=photo, caption=html[:1024], parse_mode="HTML").get("ok"):
                        return True
                except urllib.error.HTTPError:
                    pass                              # resim alınamadı -> yazı olarak gönder
            return bool(_tg("sendMessage", chat_id=chat, text=html[:4096], parse_mode="HTML",
                            disable_web_page_preview="true").get("ok"))
        except Exception as e:
            print(f"Telegram gönderilemedi ({attempt + 1}/3): {type(e).__name__}", flush=True)
            time.sleep(3)
    return False


def notify(title: str, message: str):
    title = os.environ.get("NOTIFY_PREFIX", "") + title
    print(f"🔔 {title}: {message}", flush=True)
    send_telegram(f"{title}\n{message}")
    if sys.platform == "darwin":
        safe = lambda s: s.replace("\\", "").replace('"', "'")
        try:
            subprocess.run(["osascript", "-e",
                            f'display notification "{safe(message)}" with title "{safe(title)}" sound name "Glass"'],
                           timeout=10, check=False)
        except Exception:
            pass
