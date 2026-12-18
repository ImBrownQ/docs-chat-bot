"""The chat page: store info in the sidebar, the chat history, one answer per question.

Takes the table, retriever and chat as parameters, so tests run it with fakes (AppTest)."""
import logging
from dataclasses import dataclass

import streamlit as st

from generation.answer import Answer, answer_question
from generation.citations import excerpt, source_label
from generation.qa_log import answer_record, append_record, rating_record
from ingestion.errors import ServiceError
from ingestion.settings import CHAT_MODEL
from ingestion.store import count_rows, list_sources
from retrieval.retriever import EMPTY_INDEX_MESSAGE, EmptyIndexError
from ui.file_warnings import render_file_warnings

TITLE = "Hỏi đáp tài liệu nội bộ"
PLACEHOLDER = "Nhập câu hỏi…"
SPINNER_TEXT = "Đang tìm và trả lời…"
NO_CITATION_WARNING = "Câu trả lời không có trích dẫn, hãy kiểm tra lại với tài liệu gốc."
UNEXPECTED_ERROR = "Có lỗi khi trả lời. Xem terminal."
EXCERPT_CHARS = 300
FULL_TEXT_BUTTON = "Xem đầy đủ"
FULL_TEXT_TITLE = "Đoạn nguồn"
TABLE_KIND = "table"
HISTORY_KEY = "history"
LOG_CHANNEL = "ui"
RATING_KEY_PREFIX = "rating-"
RATING_NAMES = {0: "down", 1: "up", None: None}     # st.feedback("thumbs") value → log value

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Exchange:
    """One question and what was shown for it: an answer, an error, or a notice (empty store).

    record_id: the id of its line in the question log, so a rating can point to it."""
    question: str
    record_id: str
    answer: Answer | None = None
    error: str = ""
    notice: str = ""


def answer_or_failure(question, retriever, chat):
    """Returns (answer, error, notice): one of them is set."""
    try:
        return answer_question(question, retriever, chat), "", ""
    except EmptyIndexError as empty:
        return None, "", str(empty)          # store emptied after the page opened
    except ServiceError as failure:
        return None, str(failure), ""        # the hint holds a command: CLIs only
    except Exception:
        logger.exception("Answering %r failed", question)
        return None, UNEXPECTED_ERROR, ""


def ask(question, retriever, chat, log_path):
    answer, error, notice = answer_or_failure(question, retriever, chat)
    record = answer_record(question, LOG_CHANNEL, answer=answer, error=error or notice)
    append_record(record, log_path)
    return Exchange(question, record["id"], answer=answer, error=error, notice=notice)


def save_rating(record_id, log_path):
    value = st.session_state[RATING_KEY_PREFIX + record_id]
    append_record(rating_record(record_id, RATING_NAMES[value]), log_path)


def render_rating(exchange, log_path):
    if exchange.answer is None:
        return
    st.feedback("thumbs", key=RATING_KEY_PREFIX + exchange.record_id,
                on_change=save_rating, args=(exchange.record_id, log_path))


@st.dialog(FULL_TEXT_TITLE, width="large")
def show_full_source(number, chunk):
    st.caption(f"[{number}] {source_label(chunk)}")
    if TABLE_KIND in chunk.element_kinds:
        st.markdown(chunk.text)      # a table chunk is markdown
        return
    st.text(chunk.text)              # prose as typed: markdown would turn "$...$" into LaTeX, "~" into strikethrough


def render_sources(citations, record_id):
    with st.expander(f"Nguồn ({len(citations)})"):
        for number, chunk in citations:
            st.markdown(f"**[{number}] {source_label(chunk)}**")
            st.caption(excerpt(chunk.text, EXCERPT_CHARS))
            # numbers are unique within an answer, record ids across answers
            if st.button(FULL_TEXT_BUTTON, key=f"full-{record_id}-{number}"):
                show_full_source(number, chunk)


def render_answer(answer, record_id):
    if answer.not_found:
        st.info(answer.text)
        return
    st.markdown(answer.text)
    if answer.citations:
        render_sources(answer.citations, record_id)
    if not answer.cited:
        st.warning(NO_CITATION_WARNING)


def render_reply(exchange):
    if exchange.error:
        st.error(exchange.error)
    elif exchange.notice:
        st.info(exchange.notice)
    else:
        render_answer(exchange.answer, exchange.record_id)


def render_exchange(exchange, log_path):
    with st.chat_message("user"):
        st.markdown(exchange.question)
    with st.chat_message("assistant"):
        render_reply(exchange)
        render_rating(exchange, log_path)


def render_sidebar(table, files_table, chunk_count):
    sources = list_sources(table)
    with st.sidebar:
        st.metric("Tài liệu", len(sources))
        st.metric("Đoạn", chunk_count)
        st.caption(f"Model: {CHAT_MODEL}")
        with st.expander("Danh sách tài liệu"):
            for source in sources:
                st.caption(source)
        render_file_warnings(files_table)


def render_page(table, files_table, retriever, chat, log_path):
    st.title(TITLE)
    try:
        chunk_count = count_rows(table)      # read on every run: the indexing CLI may have added files
        render_sidebar(table, files_table, chunk_count)
    except ServiceError as failure:          # Qdrant is down
        st.error(str(failure))
        return
    if chunk_count == 0:
        st.info(EMPTY_INDEX_MESSAGE)
    history = st.session_state.setdefault(HISTORY_KEY, [])
    for exchange in history:
        render_exchange(exchange, log_path)
    # "disable": no second question while this one is answered (the default would rerun and drop it)
    question = st.chat_input(PLACEHOLDER, submit_mode="disable", disabled=chunk_count == 0)
    if not question or not question.strip():
        return
    question = question.strip()
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner(SPINNER_TEXT):
            exchange = ask(question, retriever, chat, log_path)
            # before any other st call: a click during the answer (a source, a rating) reruns the script
            # at the next st call, and the answer must already be in the history to be drawn again
            history.append(exchange)
        render_reply(exchange)
        render_rating(exchange, log_path)
