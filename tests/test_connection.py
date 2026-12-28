import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from conversations.store import ConversationStore
from ui.services import connection
from ui.services.conversation_service import ConversationClient


class OptionalConversationStoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        connection.shared_conversations.clear()

    def tearDown(self):
        connection.shared_conversations.clear()

    def test_unreadable_database_returns_none_and_logs(self):
        path = self.folder / "broken.sqlite3"
        path.write_text("not a sqlite database", encoding="utf-8")

        with patch.object(connection, "CONVERSATION_DB_PATH", str(path)):
            with self.assertLogs("ui.services.connection", level="ERROR") as logs:
                result = connection.conversations_or_none()

        self.assertIsNone(result)
        self.assertTrue(any("Opening the conversation database failed" in line for line in logs.output))

    def test_newer_schema_returns_none_and_logs(self):
        path = self.folder / "newer.sqlite3"
        store = ConversationStore(path)
        store.initialize()
        with sqlite3.connect(path) as database:
            database.execute("PRAGMA user_version = 99")

        with patch.object(connection, "CONVERSATION_DB_PATH", str(path)):
            with self.assertLogs("ui.services.connection", level="ERROR") as logs:
                result = connection.conversations_or_none()

        self.assertIsNone(result)
        self.assertTrue(any("Opening the conversation database failed" in line for line in logs.output))

    def test_recovers_after_database_is_fixed(self):
        broken = self.folder / "broken.sqlite3"
        broken.write_text("not a sqlite database", encoding="utf-8")
        fixed = self.folder / "fixed.sqlite3"

        with patch.object(connection, "CONVERSATION_DB_PATH", str(broken)):
            with self.assertLogs("ui.services.connection", level="ERROR"):
                self.assertIsNone(connection.conversations_or_none())

        with patch.object(connection, "CONVERSATION_DB_PATH", str(fixed)):
            result = connection.conversations_or_none()

        self.assertIsInstance(result, ConversationClient)


if __name__ == "__main__":
    unittest.main()
