"""Data types of the UI service layer: library rows, exchanges, conversation types and upload errors."""
from dataclasses import dataclass

from conversations.errors import InvalidTitleError as InvalidTitleError
from conversations.models import ChartColumn as ChartColumn
from conversations.models import ChartDraft as ChartDraft
from conversations.models import ChartSnapshot as ChartSnapshot
from conversations.models import ChartTable as ChartTable
from conversations.models import ChunkSnapshot as ChunkSnapshot
from conversations.models import Conversation as Conversation
from conversations.models import ExchangeDraft as ExchangeDraft
from conversations.settings import DemoUser as DemoUser
from generation.answer import Answer


class UploadBusyError(Exception):
    """Another upload is being indexed."""


class ConversationUnavailableError(RuntimeError):
    """Conversation storage is not configured for this ApiClient."""


class RatingRejectedError(Exception):
    """The rating was not accepted for this account, exchange or value."""


@dataclass(frozen=True)
class DocumentRow:
    """One file in the library: its name, kind, when it was indexed and its last status."""
    source: str
    title: str
    kind: str
    indexed_at: str
    status: str
    in_store: bool
    content_hash: str = ""


@dataclass(frozen=True)
class Exchange:
    """One question and its outcome: an answer, an error, or a notice (empty store).

    record_id: the id of its line in the question log, so a rating can point to it.
    error: the technical reason, for the log; users read SERVICE_ERROR instead."""
    question: str
    record_id: str
    answer: Answer | None = None
    error: str = ""
    notice: str = ""
    conversation_id: str = ""
    exchange_id: str = ""
    rating: str | None = None
    charts: tuple[ChartSnapshot, ...] = ()
    rewritten_question: str = ""
    status: str = ""
    created_at: str = ""
    updated_at: str = ""
    table_chunks: tuple = ()


@dataclass(frozen=True)
class LoadedConversation:
    """A conversation and all its exchanges, restored from SQLite snapshots."""
    conversation: Conversation
    exchanges: tuple[Exchange, ...]
