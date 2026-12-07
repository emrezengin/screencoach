"""Text messages to the parent's phone through a Telegram bot. Only text leaves the house: times and what
happened. Never a photo, a sound or a name.

    python notify.py chat   finds the chat after you wrote /start to the bot; saves TELEGRAM_CHAT_ID to .env
    python notify.py test   sends a test message

Settings in vision/.env: TELEGRAM_BOT_TOKEN (from @BotFather) and TELEGRAM_CHAT_ID. Without them nothing is sent.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV = HERE / ".env"
API = "https://api.telegram.org/bot{token}/{method}"


def minutes(value):
    return f"{int(round(value))} dk"


def message(kind, **v):
    """The Turkish text for one event. Values are minutes."""
    if kind == "game_over":
        return f"🎮 Bugünlük oyun süresi bitti ({minutes(v['used'])})."
    if kind == "phone":
        return f"📱 Telefon {minutes(v['minutes'])} boyunca kullanıldı."
    if kind == "last_round":
        return "⏱ Son tur istendi. Onaylamak ya da reddetmek için telefon sayfasını açın."
    if kind == "screen_limit":
        return f"📺 Bugünlük ekran süresi doldu ({minutes(v['used'])})."
    if kind == "now":
        where = v.get("app") or "TV yayını / HDMI"
        return f"📺 TV'de şu an: {where} (bugün {minutes(v['minutes'])})."
    if kind == "summary":
        parts = [f"oyun {minutes(v['game'])}"]
        if v.get("tv") is not None:
            parts.append(f"TV açık {minutes(v['tv'])}")
        text = "📊 Bugün: " + ", ".join(parts)
        if v.get("apps"):
            text += " (" + ", ".join(f"{name} {minutes(m)}" for name, m in v["apps"]) + ")"
        return text + "."
    if kind == "test":
        return "✅ ScreenCoach bildirimleri çalışıyor."
    raise ValueError(f"unknown message: {kind}")


def read_env(path=ENV):
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"')
    return values


def _post(url, data):
    import requests  # here, so the tests run without it

    r = requests.post(url, data=data, timeout=10)
    return r.status_code, r.json()


class Telegram:
    """send() never raises: a parent who is not told is better than a watcher that stops."""

    def __init__(self, token, chat_id, post=_post):
        self.token, self.chat_id, self.post = (token or "").strip(), str(chat_id or "").strip(), post
        self.problem = None  # last failure, for the watcher's log

    @property
    def ready(self):
        return bool(self.token and self.chat_id)

    def call(self, method, data=None):
        return self.post(API.format(token=self.token, method=method), data or {})

    def send(self, text):
        if not self.ready:
            self.problem = "Telegram is not set up (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID in .env)"
            return False
        try:
            status, body = self.call("sendMessage", {"chat_id": self.chat_id, "text": text})
        except Exception as e:  # no network, DNS, timeout, not JSON
            self.problem = f"Telegram unreachable ({type(e).__name__})"
            return False
        if status != 200 or not body.get("ok"):
            self.problem = f"Telegram refused the message ({status}: {body.get('description', '')})"
            return False
        self.problem = None
        return True

    def chats(self):
        """Private chats that wrote to the bot: {chat id: first name}."""
        _, body = self.call("getUpdates")
        found = {}
        for u in body.get("result", []):
            chat = (u.get("message") or u.get("my_chat_member") or {}).get("chat", {})
            if chat.get("type") == "private":
                found[str(chat["id"])] = chat.get("first_name", "")
        return found


def from_env(path=ENV):
    e = read_env(path)
    return Telegram(e.get("TELEGRAM_BOT_TOKEN"), e.get("TELEGRAM_CHAT_ID"))


def main(argv):
    command = argv[1] if len(argv) > 1 else ""
    if command == "chat":
        bot = from_env()
        if not bot.token:
            sys.exit("TELEGRAM_BOT_TOKEN is empty in vision/.env")
        try:
            found = bot.chats()
        except Exception as e:
            sys.exit(f"Telegram unreachable ({type(e).__name__}); try again")
        if len(found) != 1:
            sys.exit(f"expected one private chat, found {len(found)}: write /start to the bot and try again")
        chat_id = next(iter(found))
        if "TELEGRAM_CHAT_ID" in read_env():
            print("TELEGRAM_CHAT_ID is already in .env; not changed")
        else:
            with ENV.open("a", encoding="utf-8") as f:
                f.write(f"TELEGRAM_CHAT_ID={chat_id}\n")
            print("TELEGRAM_CHAT_ID saved to vision/.env")
    elif command == "test":
        bot = from_env()
        if not bot.send(message("test")):
            sys.exit(f"not sent: {bot.problem}")
        print("sent")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
