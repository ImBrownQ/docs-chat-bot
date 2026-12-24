"""The chat screen: the documents in the sidebar, a start screen, then one answer per question.

Takes the ApiClient as a parameter, so tests run it with fakes (AppTest)."""
import logging

import streamlit as st

from ui.components.document_names import display_names
from ui.components.exchange import render_exchange, render_new_exchange
from ui.components.sidebar import render_sidebar
from ui.components.start_screen import render_empty_store, render_start_screen
from ui.config import SERVICE_ERROR
from ui.services.api_client import ServiceError
from ui.state.session import current_history, take_question

PLACEHOLDER = "Nhập câu hỏi về tài liệu…"
SEARCH_SCOPE = "Đang tìm trong: Tất cả tài liệu"

logger = logging.getLogger(__name__)


def bottom_question(disabled):
    """The question typed at the bottom, or the one of a clicked button; empty when there is none."""
    # "disable": no second question while this one is answered (the default would rerun and drop it)
    # st.bottom: without it, Streamlit also makes the page jump to its end whenever a source is opened
    typed = st.bottom.chat_input(PLACEHOLDER, submit_mode="disable", disabled=disabled)
    return (typed or take_question() or "").strip()


def render_chat(api, open_library):
    try:
        titles = api.document_titles()       # read on every run: the indexing CLI may have added files
        names = display_names(titles)
        render_sidebar(names, api.documents_to_check())
    except ServiceError as failure:          # Qdrant is down
        logger.error("Opening the chat page failed: %s %s", failure, failure.hint)
        st.error(SERVICE_ERROR)
        return
    history = current_history()
    # One slot for the whole start screen: Streamlit keeps the last run's elements, greyed out, until the script
    # ends, but an empty slot replaces them at once, so they are gone while the first question is answered.
    start_slot = st.empty()
    scroll_slot = st.empty()
    if not titles:
        render_empty_store(start_slot)
        question = bottom_question(disabled=True)
    elif not history:
        pending = take_question()
        if not pending:
            render_start_screen(start_slot, titles, open_library)
            return
        question = pending
        bottom_question(disabled=False)      # the box for the next question is ready after this answer
    else:
        question = bottom_question(disabled=False)
    if history or question:
        st.caption(SEARCH_SCOPE)
    for exchange in history:
        render_exchange(exchange, names, api, open_library)
    if question:
        render_new_exchange(question, history, names, api, scroll_slot, open_library)
