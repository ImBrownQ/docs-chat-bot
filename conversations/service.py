"""Use cases for conversations: create on first question, append, load, rename, soft delete, search."""
import dataclasses

from conversations import repository, snapshots
from conversations.errors import (
    ConversationNotFound,
    ExchangeNotFound,
    ExchangeNotOwned,
    RatingNotAllowedError,
    UnknownUserError,
)
from conversations.models import (
    ROLE_CHART_TABLE,
    AppendResult,
    ChunkSnapshot,
    Conversation,
    ConversationDetail,
    StoredExchange,
    chunk_snapshots,
    new_id,
    now_text,
    status_of,
)
from conversations.settings import DEMO_USERS, parse_demo_users
from conversations.validation import (
    auto_title,
    validate_chart_draft,
    validate_rating,
    validate_title,
)


class ConversationService:
    """All reads and writes are scoped to one demo user; the store checks ownership in each query."""

    def __init__(self, store, users=DEMO_USERS):
        self.store = store
        self.users = parse_demo_users(tuple(users))
        self._user_ids = frozenset(user.user_id for user in self.users)
        store.initialize()
        store.sync_users(self.users)

    def demo_users(self):
        return self.users

    def _require_user(self, user_id):
        if user_id not in self._user_ids:
            raise UnknownUserError(f"Unknown demo user: {user_id}")

    def _require_conversation(self, connection, user_id, conversation_id):
        row = repository.find_conversation_row(connection, user_id, conversation_id)
        if row is None:
            raise ConversationNotFound(f"Conversation not found: {conversation_id}")
        return repository.conversation_from_row(row)

    def _require_exchange_row(self, connection, user_id, exchange_id):
        row = repository.exchange_row_for_user(connection, user_id, exchange_id)
        if row is None:
            self._raise_missing_exchange(connection, user_id, exchange_id, "")
        return row

    def _raise_missing_exchange(self, connection, user_id, exchange_id, record_id):
        if exchange_id:
            owner = repository.exchange_owner(connection, exchange_id)
        else:
            owner = repository.exchange_owner_by_record(connection, record_id)
        label = exchange_id or record_id
        if owner is not None:
            raise ExchangeNotOwned(f"Exchange not owned by {user_id}: {label}")
        raise ExchangeNotFound(f"Exchange not found: {label}")

    def list_conversations(self, user_id):
        self._require_user(user_id)
        with self.store.connection() as connection:
            return repository.list_conversations(connection, user_id)

    def search_conversations(self, user_id, query):
        self._require_user(user_id)
        with self.store.connection() as connection:
            return repository.search_conversations(connection, user_id, query)

    def load_conversation(self, user_id, conversation_id):
        self._require_user(user_id)
        with self.store.connection() as connection:
            conversation = self._require_conversation(connection, user_id, conversation_id)
            exchanges = repository.load_exchanges(connection, conversation.id)
            return ConversationDetail(conversation=conversation, exchanges=exchanges)

    def rename_conversation(self, user_id, conversation_id, title):
        self._require_user(user_id)
        cleaned = validate_title(title)
        now = now_text()
        with self.store.transaction() as connection:
            conversation = self._require_conversation(connection, user_id, conversation_id)
            repository.update_conversation_title(connection, user_id, conversation_id, cleaned, now)
            return dataclasses.replace(conversation, title=cleaned, updated_at=now)

    def delete_conversation(self, user_id, conversation_id):
        self._require_user(user_id)
        now = now_text()
        with self.store.transaction() as connection:
            self._require_conversation(connection, user_id, conversation_id)
            repository.soft_delete_conversation(connection, user_id, conversation_id, now)

    def append_exchange(self, user_id, conversation_id, draft):
        self._require_user(user_id)
        status = status_of(draft)
        now = now_text()
        with self.store.transaction() as connection:
            conversation = self._conversation_for_append(connection, user_id, conversation_id, draft, now)
            position = repository.next_exchange_position(connection, conversation.id)
            exchange, table_snapshots = self._stored_exchange(conversation, position, draft, status, now)
            repository.insert_exchange(connection, exchange)
            self._insert_snapshots(connection, exchange, table_snapshots)
            if conversation_id:
                repository.touch_conversation(connection, user_id, conversation.id, now)
                conversation = dataclasses.replace(conversation, updated_at=now)
            return AppendResult(conversation=conversation, exchange=exchange)

    def _stored_exchange(self, conversation, position, draft, status, now):
        stored_chunks = chunk_snapshots(draft.answer)
        table_chunks = tuple(draft.table_chunks)
        table_offset = len(stored_chunks)
        table_snapshots = tuple(
            ChunkSnapshot(position=table_offset + index, chunk=chunk)
            for index, chunk in enumerate(table_chunks)
        )
        rewritten = draft.rewritten_question
        if not rewritten and draft.answer is not None:
            rewritten = draft.answer.rewritten_question
        exchange = StoredExchange(
            id=new_id(),
            conversation_id=conversation.id,
            position=position,
            question=draft.question,
            rewritten_question=rewritten,
            record_id=draft.record_id,
            answer=draft.answer,
            error=draft.error,
            notice=draft.notice,
            status=status,
            rating=None,
            chunks=stored_chunks,
            charts=(),
            created_at=now,
            updated_at=now,
            table_chunks=table_chunks,
        )
        return exchange, table_snapshots

    def _insert_snapshots(self, connection, exchange, table_snapshots):
        snapshots.insert_chunk_snapshots(connection, exchange.id, exchange.chunks)
        if table_snapshots:
            snapshots.insert_chunk_snapshots(
                connection, exchange.id, table_snapshots, role=ROLE_CHART_TABLE)

    def _conversation_for_append(self, connection, user_id, conversation_id, draft, now):
        if conversation_id:
            return self._require_conversation(connection, user_id, conversation_id)
        conversation = Conversation(
            id=new_id(),
            user_id=user_id,
            title=auto_title(draft.question),
            created_at=now,
            updated_at=now,
            deleted_at=None,
        )
        repository.insert_conversation(connection, conversation)
        return conversation

    def rate_exchange(self, user_id, exchange_id, rating):
        self._require_user(user_id)
        validate_rating(rating)
        now = now_text()
        with self.store.transaction() as connection:
            row = self._require_exchange_row(connection, user_id, exchange_id)
            self._apply_rating(connection, row, rating, now)
            return repository.load_exchange(connection, row["id"])

    def rate_exchange_by_record(self, user_id, record_id, rating):
        self._require_user(user_id)
        validate_rating(rating)
        now = now_text()
        with self.store.transaction() as connection:
            row = repository.exchange_row_by_record_for_user(connection, user_id, record_id)
            if row is None:
                self._raise_missing_exchange(connection, user_id, "", record_id)
            self._apply_rating(connection, row, rating, now)
            return repository.load_exchange(connection, row["id"])

    def _apply_rating(self, connection, row, rating, now):
        if row["answer_text"] is None:
            raise RatingNotAllowedError("Chỉ đánh giá được câu trả lời.")
        repository.update_rating(connection, row["id"], rating, now)

    def save_chart(self, user_id, exchange_id, draft):
        self._require_user(user_id)
        validate_chart_draft(draft)
        now = now_text()
        with self.store.transaction() as connection:
            self._require_exchange_row(connection, user_id, exchange_id)
            if draft.id:
                return snapshots.replace_chart(connection, exchange_id, draft, now)
            return snapshots.create_chart(connection, exchange_id, draft, now)

    def charts_for_exchange(self, user_id, exchange_id):
        self._require_user(user_id)
        with self.store.connection() as connection:
            self._require_exchange_row(connection, user_id, exchange_id)
            return snapshots.load_charts(connection, exchange_id)
