import sqlite3
import tempfile
import unittest
from pathlib import Path

from conversations.errors import SchemaVersionError
from conversations.settings import DemoUser
from conversations.store import BUSY_TIMEOUT_MS, MIGRATIONS, SCHEMA_VERSION, ConversationStore

EXPECTED_TABLES = {"users", "conversations", "exchanges", "exchange_chunks", "exchange_charts"}


def temporary_store_path():
    return Path(tempfile.mkdtemp()) / "nested" / "conversations.sqlite3"


class SchemaTest(unittest.TestCase):
    def test_new_database_has_tables_indexes_and_version_then_reopens(self):
        path = temporary_store_path()
        store = ConversationStore(path)
        store.initialize()

        self.assertTrue(path.is_file())
        self.assertEqual(store.schema_version(), SCHEMA_VERSION)

        reopened = ConversationStore(path)
        reopened.initialize()
        self.assertEqual(reopened.schema_version(), SCHEMA_VERSION)

        with reopened.connection() as connection:
            tables = {row["name"] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
            indexes = {row["name"] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'")}
            users_columns = [row["name"] for row in connection.execute("PRAGMA table_info(users)")]
            conversation_columns = [row["name"] for row in connection.execute("PRAGMA table_info(conversations)")]

        self.assertTrue(EXPECTED_TABLES <= tables)
        self.assertIn("idx_conversations_user_updated", indexes)
        self.assertIn("idx_exchanges_conversation", indexes)
        self.assertIn("idx_exchange_charts_exchange", indexes)
        self.assertEqual(users_columns, ["user_id", "display_name"])
        self.assertEqual(conversation_columns, ["id", "user_id", "title", "created_at", "updated_at", "deleted_at"])

    def test_wal_foreign_keys_and_busy_timeout_are_enabled(self):
        store = ConversationStore(temporary_store_path())
        store.initialize()

        with store.connection() as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(connection.execute("PRAGMA busy_timeout").fetchone()[0], BUSY_TIMEOUT_MS)
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")

    def test_foreign_key_rejects_unknown_user(self):
        store = ConversationStore(temporary_store_path())
        store.initialize()

        with store.connection() as connection:
            foreign_keys = connection.execute("PRAGMA foreign_key_list(conversations)").fetchall()
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "INSERT INTO conversations (id, user_id, title, created_at, updated_at) "
                    "VALUES ('c1', 'missing', 'T', 'now', 'now')")

        self.assertEqual([row["table"] for row in foreign_keys], ["users"])

    def test_each_operation_gets_its_own_connection(self):
        store = ConversationStore(temporary_store_path())
        store.initialize()

        with store.connection() as first, store.connection() as second:
            self.assertIsNot(first, second)
            self.assertEqual(first.execute("SELECT 1").fetchone()[0], 1)
            self.assertEqual(second.execute("SELECT 1").fetchone()[0], 1)

    def test_v1_database_is_migrated_with_existing_chunk_marked_retrieved(self):
        path = temporary_store_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as connection:
            for statement in MIGRATIONS[1]:
                connection.execute(statement)
            connection.execute("PRAGMA user_version = 1")
            connection.execute("INSERT INTO users (user_id, display_name) VALUES ('u1', 'Người Một')")
            connection.execute(
                "INSERT INTO conversations (id, user_id, title, created_at, updated_at) "
                "VALUES ('c1', 'u1', 'T', 'now', 'now')")
            connection.execute(
                "INSERT INTO exchanges (id, conversation_id, position, question, status, created_at, updated_at) "
                "VALUES ('e1', 'c1', 0, 'Hỏi', 'answered', 'now', 'now')")
            connection.execute(
                "INSERT INTO exchange_chunks (exchange_id, position, chunk_id, source, title, heading_path, "
                "text, pages, element_kinds) VALUES ('e1', 0, 'data/a.pdf#0', 'data/a.pdf', 'A', '[]', "
                "'Nội dung cũ', '[]', '[]')")

        store = ConversationStore(path)
        store.initialize()

        self.assertEqual(store.schema_version(), 2)
        with store.connection() as connection:
            columns = [row["name"] for row in connection.execute("PRAGMA table_info(exchange_chunks)")]
            row = connection.execute(
                "SELECT role, text FROM exchange_chunks WHERE exchange_id = 'e1'").fetchone()
        self.assertIn("role", columns)
        self.assertEqual((row["role"], row["text"]), ("retrieved", "Nội dung cũ"))

    def test_newer_schema_version_refuses_to_open(self):
        path = temporary_store_path()
        store = ConversationStore(path)
        store.initialize()
        with sqlite3.connect(path) as connection:
            connection.execute("PRAGMA user_version = 99")

        with self.assertRaises(SchemaVersionError):
            ConversationStore(path).initialize()


class UsersAndTransactionTest(unittest.TestCase):
    def setUp(self):
        self.store = ConversationStore(temporary_store_path())
        self.store.initialize()
        self.store.sync_users([DemoUser("u1", "Người Một")])

    def test_sync_users_updates_display_name(self):
        self.store.sync_users([DemoUser("u1", "Tên Mới")])

        with self.store.connection() as connection:
            row = connection.execute("SELECT display_name FROM users WHERE user_id = 'u1'").fetchone()

        self.assertEqual(row["display_name"], "Tên Mới")

    def test_transaction_rolls_back_all_statements_on_error(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.store.transaction() as connection:
                connection.execute(
                    "INSERT INTO conversations (id, user_id, title, created_at, updated_at) "
                    "VALUES ('c1', 'u1', 'T', 'now', 'now')")
                connection.execute(
                    "INSERT INTO conversations (id, user_id, title, created_at, updated_at) "
                    "VALUES ('c2', 'missing', 'T', 'now', 'now')")

        with self.store.connection() as connection:
            count = connection.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]

        self.assertEqual(count, 0)

    def test_transaction_commits_all_statements(self):
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO conversations (id, user_id, title, created_at, updated_at) "
                "VALUES ('c1', 'u1', 'T', 'now', 'now')")

        with self.store.connection() as connection:
            count = connection.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]

        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
