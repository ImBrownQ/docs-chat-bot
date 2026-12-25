"""SQL queries for conversations, exchanges, search and ratings."""
from conversations import snapshots
from conversations.models import (
    ROLE_CHART_TABLE,
    Conversation,
    StoredExchange,
    answer_from_snapshots,
)
from conversations.store import search_text


def conversation_from_row(row):
    return Conversation(
        id=row["id"],
        user_id=row["user_id"],
        title=row["title"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        deleted_at=row["deleted_at"],
    )


def find_conversation_row(connection, user_id, conversation_id):
    return connection.execute(
        "SELECT * FROM conversations WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (conversation_id, user_id),
    ).fetchone()


def insert_conversation(connection, conversation):
    connection.execute(
        """
        INSERT INTO conversations (id, user_id, title, created_at, updated_at, deleted_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (conversation.id, conversation.user_id, conversation.title, conversation.created_at,
         conversation.updated_at, conversation.deleted_at),
    )


def update_conversation_title(connection, user_id, conversation_id, title, updated_at):
    connection.execute(
        "UPDATE conversations SET title = ?, updated_at = ? "
        "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (title, updated_at, conversation_id, user_id),
    )


def touch_conversation(connection, user_id, conversation_id, updated_at):
    connection.execute(
        "UPDATE conversations SET updated_at = ? WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (updated_at, conversation_id, user_id),
    )


def soft_delete_conversation(connection, user_id, conversation_id, deleted_at):
    connection.execute(
        "UPDATE conversations SET deleted_at = ?, updated_at = ? "
        "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (deleted_at, deleted_at, conversation_id, user_id),
    )


def list_conversations(connection, user_id):
    rows = connection.execute(
        "SELECT * FROM conversations WHERE user_id = ? AND deleted_at IS NULL "
        "ORDER BY updated_at DESC, rowid DESC",
        (user_id,),
    ).fetchall()
    return tuple(conversation_from_row(row) for row in rows)


def search_conversations(connection, user_id, query):
    folded = search_text(query)
    if not folded:
        return list_conversations(connection, user_id)
    rows = connection.execute(
        """
        SELECT c.* FROM conversations AS c
        WHERE c.user_id = ? AND c.deleted_at IS NULL
          AND (
              instr(search_text(c.title), ?) > 0
              OR EXISTS (
                  SELECT 1 FROM exchanges AS e
                  WHERE e.conversation_id = c.id
                    AND (
                        instr(search_text(e.question), ?) > 0
                        OR instr(search_text(COALESCE(e.answer_text, '')), ?) > 0
                    )
              )
          )
        ORDER BY c.updated_at DESC, c.rowid DESC
        """,
        (user_id, folded, folded, folded),
    ).fetchall()
    return tuple(conversation_from_row(row) for row in rows)


def next_exchange_position(connection, conversation_id):
    row = connection.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 FROM exchanges WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()
    return row[0]


def insert_exchange(connection, exchange):
    answer = exchange.answer
    connection.execute(
        """
        INSERT INTO exchanges (
            id, conversation_id, position, question, rewritten_question, record_id,
            answer_text, cited, not_found, error, notice, status, rating, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            exchange.id,
            exchange.conversation_id,
            exchange.position,
            exchange.question,
            exchange.rewritten_question,
            exchange.record_id,
            answer.text if answer is not None else None,
            int(answer.cited) if answer is not None else None,
            int(answer.not_found) if answer is not None else None,
            exchange.error,
            exchange.notice,
            exchange.status,
            exchange.rating,
            exchange.created_at,
            exchange.updated_at,
        ),
    )


def stored_exchange_from_row(connection, row):
    chunk_snapshots = snapshots.load_chunk_snapshots(connection, row["id"])
    table_snapshots = snapshots.load_chunk_snapshots(connection, row["id"], ROLE_CHART_TABLE)
    charts = snapshots.load_charts(connection, row["id"])
    answer = answer_from_snapshots(
        row["answer_text"], row["cited"], row["not_found"], row["rewritten_question"], chunk_snapshots)
    return StoredExchange(
        id=row["id"],
        conversation_id=row["conversation_id"],
        position=row["position"],
        question=row["question"],
        rewritten_question=row["rewritten_question"],
        record_id=row["record_id"],
        answer=answer,
        error=row["error"],
        notice=row["notice"],
        status=row["status"],
        rating=row["rating"],
        chunks=chunk_snapshots,
        charts=charts,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        table_chunks=tuple(snapshot.chunk for snapshot in table_snapshots),
    )


def load_exchanges(connection, conversation_id):
    rows = connection.execute(
        "SELECT * FROM exchanges WHERE conversation_id = ? ORDER BY position", (conversation_id,)).fetchall()
    return tuple(stored_exchange_from_row(connection, row) for row in rows)


def exchange_row_for_user(connection, user_id, exchange_id):
    return connection.execute(
        """
        SELECT e.* FROM exchanges AS e
        JOIN conversations AS c ON c.id = e.conversation_id
        WHERE e.id = ? AND c.user_id = ? AND c.deleted_at IS NULL
        """,
        (exchange_id, user_id),
    ).fetchone()


def exchange_row_by_record_for_user(connection, user_id, record_id):
    return connection.execute(
        """
        SELECT e.* FROM exchanges AS e
        JOIN conversations AS c ON c.id = e.conversation_id
        WHERE e.record_id = ? AND c.user_id = ? AND c.deleted_at IS NULL
        ORDER BY e.created_at DESC
        LIMIT 1
        """,
        (record_id, user_id),
    ).fetchone()


def update_rating(connection, exchange_id, rating, updated_at):
    connection.execute(
        "UPDATE exchanges SET rating = ?, updated_at = ? WHERE id = ?",
        (rating, updated_at, exchange_id),
    )


def exchange_owner(connection, exchange_id):
    """The user who owns an exchange, ignoring the caller; None means the row is transient or absent."""
    return connection.execute(
        "SELECT c.user_id FROM exchanges AS e JOIN conversations AS c ON c.id = e.conversation_id WHERE e.id = ?",
        (exchange_id,),
    ).fetchone()


def exchange_owner_by_record(connection, record_id):
    return connection.execute(
        "SELECT c.user_id FROM exchanges AS e JOIN conversations AS c ON c.id = e.conversation_id "
        "WHERE e.record_id = ? ORDER BY e.created_at DESC LIMIT 1",
        (record_id,),
    ).fetchone()


def load_exchange(connection, exchange_id):
    row = connection.execute("SELECT * FROM exchanges WHERE id = ?", (exchange_id,)).fetchone()
    return stored_exchange_from_row(connection, row)
