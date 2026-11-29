import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import bot
from config import Config, ConfigError, load_config


class FakeMessage:
    def __init__(self, message_thread_id=None, chat_id=-1001234567890, is_topic_message=False):
        self.message_thread_id = message_thread_id
        self.chat_id = chat_id
        self.is_topic_message = is_topic_message or message_thread_id is not None
        self.calls = []

    async def reply_text(self, text, **kwargs):
        self.calls.append({"text": text, **kwargs})
        return SimpleNamespace()


class FakeBot:
    def __init__(self):
        self.calls = []

    async def send_message(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace()


class TestReplyTopic(unittest.IsolatedAsyncioTestCase):
    async def test_reply_preserves_message_thread_id(self):
        message = FakeMessage(message_thread_id=123)
        update = SimpleNamespace(effective_message=message)

        await bot._reply(update, "hello")

        self.assertEqual(message.calls[0]["message_thread_id"], 123)
        self.assertEqual(message.calls[0]["text"], "hello")

    async def test_reply_without_topic_uses_none(self):
        message = FakeMessage(message_thread_id=None)
        update = SimpleNamespace(effective_message=message)

        await bot._reply(update, "hello")

        self.assertIsNone(message.calls[0]["message_thread_id"])

    async def test_reply_chunks_preserves_message_thread_id_for_all_chunks(self):
        message = FakeMessage(message_thread_id=456)
        update = SimpleNamespace(effective_message=message)

        await bot._reply_chunks(update, "x" * 9000)

        self.assertGreater(len(message.calls), 1)
        self.assertTrue(all(c["message_thread_id"] == 456 for c in message.calls))

    async def test_send_chunks_passes_message_thread_id(self):
        fake_bot = FakeBot()

        await bot._send_chunks(fake_bot, -1001234567890, "report", message_thread_id=123)

        self.assertEqual(fake_bot.calls[0]["chat_id"], -1001234567890)
        self.assertEqual(fake_bot.calls[0]["message_thread_id"], 123)
        self.assertEqual(fake_bot.calls[0]["text"], "report")

    async def test_send_chunks_without_topic_uses_none(self):
        fake_bot = FakeBot()

        await bot._send_chunks(fake_bot, 123456789, "report")

        self.assertIsNone(fake_bot.calls[0]["message_thread_id"])

    async def test_cmd_id_shows_chat_and_thread_ids(self):
        message = FakeMessage(message_thread_id=123)
        chat = SimpleNamespace(id=-1001234567890, is_forum=True)
        user = SimpleNamespace(id=777)
        update = SimpleNamespace(effective_chat=chat, effective_message=message, effective_user=user)

        await bot.cmd_id(update, SimpleNamespace())

        text = message.calls[0]["text"]
        self.assertIn("chat ID", text)
        self.assertIn("-1001234567890", text)
        self.assertIn("message_thread_id", text)
        self.assertIn("123", text)
        self.assertIn("TELEGRAM_MESSAGE_THREAD_ID=123", text)
        self.assertIn("TELEGRAM_CHAT_ID=-1001234567890", text)
        self.assertIn("ALLOWED_CHAT_IDS=-1001234567890", text)
        self.assertEqual(message.calls[0]["message_thread_id"], 123)


class TestConfigTopic(unittest.TestCase):
    def _load(self, env):
        base = {
            "TELEGRAM_BOT_TOKEN": "123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw",
            "REMNAWAVE_URL": "https://panel.example.com",
            "REMNAWAVE_TOKEN": "x",
        }
        with patch("config._load_dotenv", lambda: None), patch.dict(os.environ, {**base, **env}, clear=True):
            return load_config()

    def test_default_none(self):
        cfg = self._load({})
        self.assertIsNone(cfg.telegram_message_thread_id)

    def test_parse_message_thread_id(self):
        cfg = self._load({"TELEGRAM_CHAT_ID": "-1001234567890", "TELEGRAM_MESSAGE_THREAD_ID": "123"})
        self.assertEqual(cfg.telegram_chat_id, -1001234567890)
        self.assertEqual(cfg.telegram_message_thread_id, 123)
        self.assertEqual(cfg.allowed_chat_ids, [-1001234567890])
        self.assertEqual(cfg.report_chat_ids, [-1001234567890])

    def test_empty_message_thread_id_is_none(self):
        cfg = self._load({"TELEGRAM_MESSAGE_THREAD_ID": ""})
        self.assertIsNone(cfg.telegram_message_thread_id)

    def test_invalid_message_thread_id(self):
        with self.assertRaises(ConfigError):
            self._load({"TELEGRAM_MESSAGE_THREAD_ID": "abc"})

    def test_allowed_chat_ids_by_chat_id_not_thread(self):
        cfg = self._load({
            "TELEGRAM_CHAT_ID": "-1001234567890",
            "TELEGRAM_MESSAGE_THREAD_ID": "123",
            "ALLOWED_CHAT_IDS": "-1001234567890,987654321",
        })
        self.assertEqual(cfg.allowed_chat_ids, [-1001234567890, 987654321])
        self.assertEqual(cfg.telegram_message_thread_id, 123)


class TestApplicationWiring(unittest.TestCase):
    def test_build_application_sets_report_thread_id(self):
        cfg = Config(
            telegram_bot_token="123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw",
            remnawave_url="https://panel.example.com",
            remnawave_token="x",
            telegram_chat_id=-1001234567890,
            telegram_message_thread_id=123,
            allowed_chat_ids=[-1001234567890],
        )
        app = bot.build_application(cfg)
        self.assertEqual(app.bot_data[bot.BOT_DATA_REPORT_MESSAGE_THREAD_ID], 123)
        self.assertEqual(app.bot_data[bot.BOT_DATA_REPORT_CHAT_IDS], [-1001234567890])
        self.assertEqual(app.bot_data[bot.BOT_DATA_ALLOWED], {-1001234567890})


if __name__ == "__main__":
    unittest.main()
