import unittest

from formatting import (
    STATUS_CONNECTING,
    STATUS_DISABLED,
    STATUS_OFFLINE,
    STATUS_ONLINE,
    chunk_text,
    format_status_report,
    human_bytes,
    human_duration,
    node_status,
)

ONLINE_NODE = {
    "uuid": "u1",
    "name": "Germany-1",
    "countryCode": "DE",
    "address": "1.2.3.4",
    "port": 443,
    "isConnected": True,
    "isDisabled": False,
    "isConnecting": False,
    "usersOnline": 7,
    "xrayUptime": 90061,
    "trafficUsedBytes": 5_368_709_120,
    "trafficLimitBytes": 0,
}
OFFLINE_NODE = {
    "uuid": "u2",
    "name": "Finland & Co",
    "isConnected": False,
    "isDisabled": False,
    "isConnecting": False,
    "usersOnline": 0,
    "lastStatusMessage": "dial tcp: connection refused",
}
DISABLED_NODE = {"uuid": "u3", "name": "Spare", "isDisabled": True, "isConnected": False}
CONNECTING_NODE = {"uuid": "u4", "name": "New", "isConnected": False, "isConnecting": True}


class TestNodeStatus(unittest.TestCase):
    def test_online(self):
        self.assertEqual(node_status(ONLINE_NODE), STATUS_ONLINE)

    def test_offline(self):
        self.assertEqual(node_status(OFFLINE_NODE), STATUS_OFFLINE)

    def test_disabled_beats_connected(self):
        self.assertEqual(node_status({"isDisabled": True, "isConnected": True}), STATUS_DISABLED)

    def test_connecting(self):
        self.assertEqual(node_status(CONNECTING_NODE), STATUS_CONNECTING)


class TestHumanize(unittest.TestCase):
    def test_bytes(self):
        self.assertEqual(human_bytes(0), "0 B")
        self.assertEqual(human_bytes(1023), "1023 B")
        self.assertEqual(human_bytes(1024), "1.00 KB")
        self.assertEqual(human_bytes(5_368_709_120), "5.00 GB")
        self.assertEqual(human_bytes(None), "—")
        self.assertEqual(human_bytes("not-a-number"), "—")

    def test_duration(self):
        self.assertEqual(human_duration(0), "0с")
        self.assertEqual(human_duration(90061), "1д 1ч 1м 1с")
        self.assertEqual(human_duration(3600), "1ч")


class TestReport(unittest.TestCase):
    def test_counts_and_escaping(self):
        nodes = [ONLINE_NODE, OFFLINE_NODE, DISABLED_NODE, CONNECTING_NODE]
        text = format_status_report(nodes)
        # сводка
        self.assertIn("Нод: <b>4</b>", text)
        self.assertIn("онлайн: <b>1</b>", text)
        self.assertIn("офлайн: <b>1</b>", text)
        self.assertIn("отключены: <b>1</b>", text)
        self.assertIn("подключаются: <b>1</b>", text)
        self.assertIn("Пользователей онлайн: <b>7</b>", text)
        # HTML-экранирование имени ноды
        self.assertIn("Finland &amp; Co", text)
        self.assertNotIn("Finland & Co", text)
        # имя онлайн-ноды и её детали
        self.assertIn("Germany-1", text)
        self.assertIn("5.00 GB", text)
        # статусное сообщение показывается только для проблемных нод
        self.assertIn("connection refused", text)

    def test_empty(self):
        text = format_status_report([])
        self.assertIn("Ноды не найдены.", text)
        self.assertIn("Нод: <b>0</b>", text)


class TestChunking(unittest.TestCase):
    def test_short(self):
        self.assertEqual(chunk_text("hello"), ["hello"])

    def test_long_split_on_lines(self):
        text = "\n".join(f"line {i}" for i in range(1000))
        chunks = chunk_text(text, limit=100)
        self.assertTrue(all(len(c) <= 100 for c in chunks))
        self.assertGreater(len(chunks), 1)
        # ничего не потеряно
        self.assertEqual("\n".join(chunks), text)


if __name__ == "__main__":
    unittest.main()
