"""UI-facing wrapper around the conversation service: returns UI Exchange and LoadedConversation types."""
from conversations.models import ChartDraft, ExchangeDraft
from conversations.service import ConversationService
from ui.services.api_types import (
    Exchange,
    LoadedConversation,
)


def exchange_from_stored(stored):
    return Exchange(
        question=stored.question,
        record_id=stored.record_id,
        answer=stored.answer,
        error=stored.error,
        notice=stored.notice,
        conversation_id=stored.conversation_id,
        exchange_id=stored.id,
        rating=stored.rating,
        charts=stored.charts,
        rewritten_question=stored.rewritten_question,
        status=stored.status,
        created_at=stored.created_at,
        updated_at=stored.updated_at,
        table_chunks=stored.table_chunks,
    )


def draft_from_exchange(exchange):
    rewritten = exchange.rewritten_question
    if not rewritten and exchange.answer is not None:
        rewritten = exchange.answer.rewritten_question
    return ExchangeDraft(
        question=exchange.question,
        record_id=exchange.record_id,
        answer=exchange.answer,
        error=exchange.error,
        notice=exchange.notice,
        rewritten_question=rewritten,
        table_chunks=tuple(exchange.table_chunks),
    )


class ConversationClient:
    """Conversation contract for the UI; every method takes the selected demo user id."""

    def __init__(self, service: ConversationService):
        self.service = service

    def demo_users(self):
        return self.service.demo_users()

    def list_conversations(self, user_id):
        return self.service.list_conversations(user_id)

    def load_conversation(self, user_id, conversation_id):
        detail = self.service.load_conversation(user_id, conversation_id)
        exchanges = tuple(exchange_from_stored(stored) for stored in detail.exchanges)
        return LoadedConversation(conversation=detail.conversation, exchanges=exchanges)

    def rename_conversation(self, user_id, conversation_id, title):
        return self.service.rename_conversation(user_id, conversation_id, title)

    def delete_conversation(self, user_id, conversation_id):
        self.service.delete_conversation(user_id, conversation_id)

    def search_conversations(self, user_id, query):
        return self.service.search_conversations(user_id, query)

    def rate(self, user_id, record_id, rating, exchange_id=""):
        if exchange_id:
            stored = self.service.rate_exchange(user_id, exchange_id, rating)
        else:
            stored = self.service.rate_exchange_by_record(user_id, record_id, rating)
        return exchange_from_stored(stored)

    def save_chart(self, user_id, exchange_id, chart: ChartDraft):
        return self.service.save_chart(user_id, exchange_id, chart)

    def charts(self, user_id, exchange_id):
        return self.service.charts_for_exchange(user_id, exchange_id)

    def append_exchange(self, user_id, conversation_id, exchange: Exchange):
        result = self.service.append_exchange(user_id, conversation_id or None, draft_from_exchange(exchange))
        return exchange_from_stored(result.exchange)

    def history_exchanges(self, user_id, conversation_id):
        detail = self.service.load_conversation(user_id, conversation_id)
        return tuple(exchange_from_stored(stored) for stored in detail.exchanges)
