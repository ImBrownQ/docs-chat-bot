"""Data models shared by the conversation store and its callers."""
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from conversations.errors import InvalidExchangeError
from generation.answer import Answer
from ingestion.models import Chunk

STATUS_ANSWERED = "answered"
STATUS_ERROR = "error"
STATUS_NOTICE = "notice"
ROLE_RETRIEVED = "retrieved"
ROLE_CHART_TABLE = "chart_table"
TITLE_MAX_CHARS = 60
DEFAULT_TITLE = "Cuộc trò chuyện mới"
ELLIPSIS = "…"


def now_text():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def new_id():
    return uuid.uuid4().hex


@dataclass(frozen=True)
class Conversation:
    id: str
    user_id: str
    title: str
    created_at: str
    updated_at: str
    deleted_at: str | None = None


@dataclass(frozen=True)
class ChunkSnapshot:
    position: int
    chunk: Chunk
    citation_number: int | None = None
    citation_order: int | None = None


@dataclass(frozen=True)
class ChartColumn:
    name: str
    unit: str
    values: tuple


@dataclass(frozen=True)
class ChartTable:
    labels: tuple
    columns: tuple
    has_total: bool = False


@dataclass(frozen=True)
class ChartDraft:
    source: str
    table_key: str
    label: str
    kind: str
    selected_columns: tuple
    table: ChartTable
    id: str = ""
    position: int | None = None


@dataclass(frozen=True)
class ChartSnapshot:
    id: str
    exchange_id: str
    position: int
    source: str
    table_key: str
    label: str
    kind: str
    selected_columns: tuple
    table: ChartTable
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ExchangeDraft:
    question: str
    record_id: str = ""
    answer: Answer | None = None
    error: str = ""
    notice: str = ""
    rewritten_question: str = ""
    table_chunks: tuple = ()


@dataclass(frozen=True)
class StoredExchange:
    id: str
    conversation_id: str
    position: int
    question: str
    rewritten_question: str
    record_id: str
    answer: Answer | None
    error: str
    notice: str
    status: str
    rating: str | None
    chunks: tuple
    charts: tuple
    created_at: str
    updated_at: str
    table_chunks: tuple = ()


@dataclass(frozen=True)
class ConversationDetail:
    conversation: Conversation
    exchanges: tuple


@dataclass(frozen=True)
class AppendResult:
    conversation: Conversation
    exchange: StoredExchange


def status_of(draft):
    if draft.answer is not None:
        return STATUS_ANSWERED
    if draft.error:
        return STATUS_ERROR
    if draft.notice:
        return STATUS_NOTICE
    raise InvalidExchangeError("An exchange needs an answer, an error, or a notice.")


def chunk_snapshots(answer):
    if answer is None:
        return ()
    citation_numbers = {}
    citation_orders = {}
    for order, (number, chunk) in enumerate(answer.citations):
        citation_numbers.setdefault(chunk.chunk_id, number)
        citation_orders.setdefault(chunk.chunk_id, order)
    snapshots = []
    for position, chunk in enumerate(answer.chunks):
        snapshots.append(ChunkSnapshot(
            position=position,
            chunk=chunk,
            citation_number=citation_numbers.get(chunk.chunk_id),
            citation_order=citation_orders.get(chunk.chunk_id),
        ))
    return tuple(snapshots)


def answer_from_snapshots(answer_text, cited, not_found, rewritten_question, snapshots):
    if answer_text is None:
        return None
    cited_snapshots = [snapshot for snapshot in snapshots if snapshot.citation_number is not None]
    cited_snapshots.sort(key=lambda snapshot: snapshot.citation_order or 0)
    citations = tuple((snapshot.citation_number, snapshot.chunk) for snapshot in cited_snapshots)
    chunks = tuple(snapshot.chunk for snapshot in snapshots)
    return Answer(
        text=answer_text,
        citations=citations,
        cited=bool(cited),
        not_found=bool(not_found),
        chunks=chunks,
        rewritten_question=rewritten_question,
    )
