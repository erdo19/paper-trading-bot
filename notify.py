"""İşlem bildirimleri: Mac bildirimi (her zaman) + isteğe bağlı telefon bildirimi (NTFY_TOPIC)."""
import os
import subprocess
import sys
import urllib.request


def notify(title: str, message: str):
    print(f"🔔 {title}: {message}", flush=True)
    if sys.platform == "darwin":
        safe = lambda s: s.replace("\\", "").replace('"', "'")
        try:
            subprocess.run(["osascript", "-e",
                            f'display notification "{safe(message)}" with title "{safe(title)}" sound name "Glass"'],
                           timeout=10, check=False)
        except Exception:
            pass
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        try:
            req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=message.encode(),
                                         headers={"Title": title.encode("ascii", "ignore").decode()})
            urllib.request.urlopen(req, timeout=10)
        except Exception:
            pass
