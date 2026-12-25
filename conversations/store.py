"""SQLite storage for conversations: per-operation connections, WAL, schema migrations."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from conversations.errors import SchemaVersionError
from ingestion.text_cleaning import clean_text

SCHEMA_VERSION = 2
BUSY_TIMEOUT_MS = 5000
BUSY_TIMEOUT_SECONDS = BUSY_TIMEOUT_MS / 1000

SCHEMA_V1 = (
    """
    CREATE TABLE users (
        user_id TEXT PRIMARY KEY,
        display_name TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE conversations (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(user_id),
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        deleted_at TEXT
    )
    """,
    """
    CREATE INDEX idx_conversations_user_updated
    ON conversations (user_id, deleted_at, updated_at DESC)
    """,
    """
    CREATE TABLE exchanges (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL REFERENCES conversations(id),
        position INTEGER NOT NULL,
        question TEXT NOT NULL,
        rewritten_question TEXT NOT NULL DEFAULT '',
        record_id TEXT NOT NULL DEFAULT '',
        answer_text TEXT,
        cited INTEGER,
        not_found INTEGER,
        error TEXT NOT NULL DEFAULT '',
        notice TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL,
        rating TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (conversation_id, position)
    )
    """,
    "CREATE INDEX idx_exchanges_conversation ON exchanges (conversation_id, position)",
    "CREATE INDEX idx_exchanges_record ON exchanges (record_id)",
    """
    CREATE TABLE exchange_chunks (
        exchange_id TEXT NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        chunk_id TEXT NOT NULL,
        source TEXT NOT NULL,
        title TEXT NOT NULL,
        heading_path TEXT NOT NULL,
        text TEXT NOT NULL,
        pages TEXT NOT NULL,
        element_kinds TEXT NOT NULL,
        table_id TEXT,
        table_part INTEGER,
        citation_number INTEGER,
        citation_order INTEGER,
        PRIMARY KEY (exchange_id, position)
    )
    """,
    """
    CREATE TABLE exchange_charts (
        id TEXT PRIMARY KEY,
        exchange_id TEXT NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        source TEXT NOT NULL,
        table_key TEXT NOT NULL,
        label TEXT NOT NULL,
        kind TEXT NOT NULL,
        selected_columns TEXT NOT NULL,
        labels TEXT NOT NULL,
        has_total INTEGER NOT NULL DEFAULT 0,
        columns TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (exchange_id, position)
    )
    """,
    "CREATE INDEX idx_exchange_charts_exchange ON exchange_charts (exchange_id, position)",
)

SCHEMA_V2 = ("ALTER TABLE exchange_chunks ADD COLUMN role TEXT NOT NULL DEFAULT 'retrieved'",)

MIGRATIONS = {1: SCHEMA_V1, 2: SCHEMA_V2}


def search_text(value):
    return clean_text(value or "").casefold()


class ConversationStore:
    """Each operation opens its own connection, so Streamlit threads never share one."""

    def __init__(self, db_path):
        self.db_path = Path(db_path)

    def connect(self):
        connection = sqlite3.connect(str(self.db_path), timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        connection.create_function("search_text", 1, search_text)
        return connection

    @contextmanager
    def connection(self):
        connection = self.connect()
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self):
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def initialize(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            self._migrate(connection)

    def _migrate(self, connection):
        current = connection.execute("PRAGMA user_version").fetchone()[0]
        if current > SCHEMA_VERSION:
            raise SchemaVersionError(
                f"Database schema version {current} is newer than supported version {SCHEMA_VERSION}.")
        for version in range(current + 1, SCHEMA_VERSION + 1):
            self._apply_version(connection, version)

    def _apply_version(self, connection, version):
        connection.execute("BEGIN IMMEDIATE")
        try:
            for statement in MIGRATIONS[version]:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {version}")
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise

    def schema_version(self):
        with self.connection() as connection:
            return connection.execute("PRAGMA user_version").fetchone()[0]

    def sync_users(self, users):
        with self.transaction() as connection:
            for user in users:
                connection.execute(
                    "INSERT INTO users (user_id, display_name) VALUES (?, ?) "
                    "ON CONFLICT(user_id) DO UPDATE SET display_name = excluded.display_name",
                    (user.user_id, user.display_name),
                )
