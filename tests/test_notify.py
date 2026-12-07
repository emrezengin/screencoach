"""Tests for the Telegram messages (vision/notify.py). No network: the HTTP call is replaced."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "vision"))
import notify  # noqa: E402


class FakePost:
    def __init__(self, answer=(200, {"ok": True}), error=None):
        self.answer, self.error, self.calls = answer, error, []

    def __call__(self, url, data):
        self.calls.append((url, data))
        if self.error:
            raise self.error
        return self.answer


class MessageTest(unittest.TestCase):
    def test_texts_carry_minutes_only(self):
        self.assertEqual(notify.message("game_over", used=60), "🎮 Bugünlük oyun süresi bitti (60 dk).")
        self.assertEqual(notify.message("phone", minutes=15), "📱 Telefon 15 dk boyunca kullanıldı.")
        self.assertIn("Son tur", notify.message("last_round"))
        self.assertEqual(notify.message("screen_limit", used=119.6), "📺 Bugünlük ekran süresi doldu (120 dk).")

    def test_summary_without_and_with_tv_time(self):
        self.assertEqual(notify.message("summary", game=42), "📊 Bugün: oyun 42 dk.")
        self.assertEqual(notify.message("summary", game=42, tv=95), "📊 Bugün: oyun 42 dk, TV açık 95 dk.")
        self.assertEqual(notify.message("summary", game=42, tv=95, apps=[("YouTube", 50), ("Netflix", 20.4)]),
                         "📊 Bugün: oyun 42 dk, TV açık 95 dk (YouTube 50 dk, Netflix 20 dk).")

    def test_now_on_the_tv(self):
        self.assertEqual(notify.message("now", app="YouTube", minutes=35), "📺 TV'de şu an: YouTube (bugün 35 dk).")
        self.assertEqual(notify.message("now", app=None, minutes=80), "📺 TV'de şu an: TV yayını / HDMI (bugün 80 dk).")

    def test_unknown_kind_is_an_error(self):
        with self.assertRaises(ValueError):
            notify.message("photo")


class SendTest(unittest.TestCase):
    def test_sends_text_to_the_chat(self):
        post = FakePost()
        bot = notify.Telegram("123:abc", "42", post=post)
        self.assertTrue(bot.send("merhaba"))
        url, data = post.calls[0]
        self.assertTrue(url.endswith("/bot123:abc/sendMessage"))
        self.assertEqual(data, {"chat_id": "42", "text": "merhaba"})
        self.assertIsNone(bot.problem)

    def test_not_set_up_sends_nothing(self):
        post = FakePost()
        for token, chat in (("", "42"), ("123:abc", ""), (None, None)):
            bot = notify.Telegram(token, chat, post=post)
            self.assertFalse(bot.send("x"))
            self.assertIn("not set up", bot.problem)
        self.assertEqual(post.calls, [])

    def test_no_network_does_not_raise(self):
        bot = notify.Telegram("123:abc", "42", post=FakePost(error=OSError("no route")))
        self.assertFalse(bot.send("x"))
        self.assertEqual(bot.problem, "Telegram unreachable (OSError)")

    def test_refused_message_is_reported_and_cleared_after_success(self):
        post = FakePost(answer=(403, {"ok": False, "description": "Forbidden: bot was blocked by the user"}))
        bot = notify.Telegram("123:abc", "42", post=post)
        self.assertFalse(bot.send("x"))
        self.assertIn("403", bot.problem)
        post.answer = (200, {"ok": True})
        self.assertTrue(bot.send("x"))
        self.assertIsNone(bot.problem)


class SetupTest(unittest.TestCase):
    def test_chats_lists_private_chats_only(self):
        updates = {"ok": True, "result": [
            {"message": {"chat": {"id": 42, "type": "private", "first_name": "Veli"}, "text": "/start"}},
            {"message": {"chat": {"id": -100, "type": "group"}, "text": "hi"}},
        ]}
        bot = notify.Telegram("123:abc", "", post=FakePost(answer=(200, updates)))
        self.assertEqual(bot.chats(), {"42": "Veli"})

    def test_env_file_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            path.write_text('# comment\nTELEGRAM_BOT_TOKEN="123:abc"\nTELEGRAM_CHAT_ID=42\n', encoding="utf-8")
            bot = notify.from_env(path)
            self.assertEqual((bot.token, bot.chat_id, bot.ready), ("123:abc", "42", True))


if __name__ == "__main__":
    unittest.main()
