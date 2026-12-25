"""Question and summary flows for ApiClient: answer, log to QA JSONL, then persist to the conversation store."""
import logging
from dataclasses import replace
from operator import attrgetter

from conversations.errors import (
    ConversationError,
    ConversationNotFound,
    ExchangeNotOwned,
    InvalidRatingError,
    RatingNotAllowedError,
    UnknownUserError,
)
from conversations.models import now_text
from generation.answer import answer_question
from generation.history import turns_from_exchanges
from generation.qa_log import answer_record, append_record, rating_record
from generation.rewrite import RewriteError
from generation.summary import summarize_document
from ingestion.errors import ServiceError
from ingestion.store import list_source_chunks
from retrieval.retriever import EmptyIndexError
from ui.services.api_types import Exchange, RatingRejectedError
from ui.services.chart_sources import chart_table_chunks

LOG_CHANNEL = "ui"
UNEXPECTED_ERROR = "Có lỗi khi trả lời. Xem terminal."       # for the question log; users read SERVICE_ERROR
EMPTY_DOCUMENT_NOTICE = "Tài liệu này chưa có nội dung để tóm tắt."
SAFE_REWRITE_ERROR = "Đã có lỗi xảy ra, vui lòng thử lại sau."

logger = logging.getLogger(__name__)


class HistoryError(Exception):
    """The selected conversation's saved history could not be read."""


def summary_question(title):
    return f"Tóm tắt tài liệu “{title}”"


def merge_history(stored, unsaved):
    merged = list(stored)
    seen = {item.record_id for item in merged}
    for item in unsaved:
        if item.record_id not in seen:
            merged.append(item)
            seen.add(item.record_id)
    return sorted(merged, key=attrgetter("created_at"))


def load_history(api, user_id, conversation_id, unsaved=()):
    unsaved = tuple(unsaved or ())
    if api.conversations is None or not user_id or not conversation_id:
        return turns_from_exchanges(merge_history((), unsaved))
    try:
        stored = api.conversations.history_exchanges(user_id, conversation_id)
    except Exception as failure:
        logger.exception("Loading history of conversation %s failed", conversation_id)
        raise HistoryError("Không đọc được lịch sử hội thoại.") from failure
    return turns_from_exchanges(merge_history(stored, unsaved))


def save_exchange(api, user_id, conversation_id, exchange):
    if api.conversations is None or not user_id:
        return exchange
    try:
        return api.conversations.append_exchange(user_id, conversation_id, exchange)
    except ConversationNotFound:
        logger.info("Conversation %s was deleted while answering; saving exchange in a new conversation",
                    conversation_id)
        try:
            return api.conversations.append_exchange(user_id, "", exchange)
        except Exception:
            logger.exception("Saving exchange for deleted conversation %s failed", conversation_id)
            return replace(exchange, conversation_id="")
    except Exception:
        logger.exception("Saving exchange for conversation %s failed", conversation_id)
        return replace(exchange, conversation_id=conversation_id or "")


def source_tables(api, question, answer):
    if answer is None:
        return ()
    load_chunks = getattr(api, "document_chunks", None)
    if load_chunks is None:
        return ()
    try:
        return chart_table_chunks(question, answer, load_chunks)
    except Exception:
        logger.exception("Reading chart source tables for %r failed", question)
        return ()


def answer_or_failure(api, question, history=()):
    """Returns (answer, error, notice): one of them is set."""
    try:
        answer = answer_question(question, api.retriever, api.chat, history=history)
        return answer, "", ""
    except EmptyIndexError as empty:
        return None, "", str(empty)          # store emptied after the page opened
    except RewriteError:
        logger.exception("Rewriting follow-up question %r failed", question)
        return None, SAFE_REWRITE_ERROR, ""
    except ServiceError as failure:
        logger.error("Answering failed: %s %s", failure, failure.hint)
        return None, str(failure), ""
    except Exception:
        logger.exception("Answering %r failed", question)
        return None, UNEXPECTED_ERROR, ""


def ask(api, question, user_id="", conversation_id="", unsaved=()):
    try:
        history = load_history(api, user_id, conversation_id, unsaved)
    except HistoryError:
        answer, error, notice = None, SAFE_REWRITE_ERROR, ""
    else:
        answer, error, notice = answer_or_failure(api, question, history)
    record = answer_record(question, LOG_CHANNEL, answer=answer, error=error or notice)
    append_record(record, api.log_path)
    rewritten = answer.rewritten_question if answer is not None else ""
    exchange = Exchange(question, record["id"], answer=answer, error=error, notice=notice,
                        rewritten_question=rewritten,
                        table_chunks=source_tables(api, question, answer), created_at=now_text())
    return save_exchange(api, user_id, conversation_id, exchange)


def rate(api, record_id, rating, user_id="", exchange_id=""):
    updated = None
    if user_id and api.conversations is not None:
        try:
            updated = api.conversations.rate(user_id, record_id, rating, exchange_id=exchange_id)
        except (InvalidRatingError, RatingNotAllowedError, UnknownUserError, ExchangeNotOwned) as failure:
            logger.error("Rating %r for %s was rejected: %s", rating, record_id, failure)
            raise RatingRejectedError(str(failure)) from failure
        except ConversationError as failure:
            logger.error("Rating %r for %s was not persisted: %s", rating, record_id, failure)
            updated = None
        except Exception:
            logger.exception("Saving rating %r for %s failed", rating, record_id)
            updated = None
    append_record(rating_record(record_id, rating), api.log_path)
    return updated


def summarize(api, source, user_id="", conversation_id=""):
    """Summarize one whole document as an exchange, logged like an answer."""
    question = summary_question(source)
    try:
        chunks = tuple(list_source_chunks(api.table, source))
        if not chunks:
            answer, error, notice = None, "", EMPTY_DOCUMENT_NOTICE
        else:
            question = summary_question(chunks[0].title or source)
            answer, error, notice = summarize_document(chunks, api.chat), "", ""
    except ServiceError as failure:
        logger.error("Summarizing %s failed: %s %s", source, failure, failure.hint)
        answer, error, notice = None, str(failure), ""
    except Exception:
        logger.exception("Summarizing %r failed", source)
        answer, error, notice = None, UNEXPECTED_ERROR, ""
    record = answer_record(question, LOG_CHANNEL, answer=answer, error=error or notice)
    append_record(record, api.log_path)
    exchange = Exchange(question, record["id"], answer=answer, error=error, notice=notice,
                        table_chunks=source_tables(api, question, answer), created_at=now_text())
    return save_exchange(api, user_id, conversation_id, exchange)
