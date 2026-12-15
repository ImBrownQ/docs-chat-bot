"""The chat page: store info in the sidebar, the chat history, one answer per question.

Takes the table, embedder and chat as parameters, so tests run it with fakes (AppTest)."""
import logging
from dataclasses import dataclass

import streamlit as st

from generation.answer import Answer, answer_question
from generation.citations import excerpt, source_label
from ingestion.ollama import OllamaError
from ingestion.settings import CHAT_MODEL
from ingestion.store import count_rows, list_sources
from retrieval.search import EMPTY_INDEX_MESSAGE, EmptyIndexError

TITLE = "Hỏi đáp tài liệu nội bộ"
PLACEHOLDER = "Nhập câu hỏi…"
SPINNER_TEXT = "Đang tìm và trả lời…"
NO_CITATION_WARNING = "Câu trả lời không có trích dẫn, hãy kiểm tra lại với tài liệu gốc."
UNEXPECTED_ERROR = "Có lỗi khi trả lời. Xem terminal."
EXCERPT_CHARS = 300
HISTORY_KEY = "history"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Exchange:
    """One question and what was shown for it: an answer, an error, or a notice (empty store)."""
    question: str
    answer: Answer | None = None
    error: str = ""
    notice: str = ""


def ask(question, table, embedder, chat):
    try:
        answer = answer_question(question, table, embedder, chat)
    except EmptyIndexError as empty:
        return Exchange(question, notice=str(empty))       # store emptied after the page opened
    except OllamaError as failure:
        return Exchange(question, error=str(failure))       # the hint holds a command: CLIs only
    except Exception:
        logger.exception("Answering %r failed", question)
        return Exchange(question, error=UNEXPECTED_ERROR)
    return Exchange(question, answer=answer)


def render_sources(citations):
    with st.expander(f"Nguồn ({len(citations)})"):
        for number, chunk in citations:
            st.markdown(f"**[{number}] {source_label(chunk)}**")
            st.caption(excerpt(chunk.text, EXCERPT_CHARS))


def render_answer(answer):
    if answer.not_found:
        st.info(answer.text)
        return
    st.markdown(answer.text)
    if answer.citations:
        render_sources(answer.citations)
    if not answer.cited:
        st.warning(NO_CITATION_WARNING)


def render_reply(exchange):
    if exchange.error:
        st.error(exchange.error)
    elif exchange.notice:
        st.info(exchange.notice)
    else:
        render_answer(exchange.answer)


def render_exchange(exchange):
    with st.chat_message("user"):
        st.markdown(exchange.question)
    with st.chat_message("assistant"):
        render_reply(exchange)


def render_sidebar(table, chunk_count):
    sources = list_sources(table)
    with st.sidebar:
        st.metric("Tài liệu", len(sources))
        st.metric("Đoạn", chunk_count)
        st.caption(f"Model: {CHAT_MODEL}")
        with st.expander("Danh sách tài liệu"):
            for source in sources:
                st.caption(source)


def render_page(table, embedder, chat):
    st.title(TITLE)
    chunk_count = count_rows(table)      # read on every run: the indexing CLI may have added files
    render_sidebar(table, chunk_count)
    if chunk_count == 0:
        st.info(EMPTY_INDEX_MESSAGE)
    history = st.session_state.setdefault(HISTORY_KEY, [])
    for exchange in history:
        render_exchange(exchange)
    # "disable": no second question while this one is answered (the default would rerun and drop it)
    question = st.chat_input(PLACEHOLDER, submit_mode="disable", disabled=chunk_count == 0)
    if not question or not question.strip():
        return
    question = question.strip()
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner(SPINNER_TEXT):
            exchange = ask(question, table, embedder, chat)
        render_reply(exchange)
    history.append(exchange)
