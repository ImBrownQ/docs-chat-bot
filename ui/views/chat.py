"""The chat screen: stored conversations in the sidebar, a start screen, and restored/live exchanges.

Takes the ApiClient as a parameter, so tests run it with fakes (AppTest)."""
import logging

import streamlit as st

from ui.components.account import demo_users_of
from ui.components.conversations import render_conversation_list, render_starting_conversations
from ui.components.exchange import STILL_ANSWERING, render_exchange, render_new_exchange
from ui.components.sidebar import render_sidebar
from ui.components.start_screen import HERO_INPUT_KEY, render_empty_store, render_start_screen
from ui.config import SERVICE_ERROR
from ui.services.api_client import ServiceError
from ui.state.session import (
    HISTORY_KEY,
    answered_box,
    current_history,
    merge_exchanges,
    move_transients,
    queue_question,
    select_conversation,
    selected_conversation_id,
    settle_answered,
    take_question,
    transient_for,
    waiting_questions,
)

PLACEHOLDER = "Nhập câu hỏi về tài liệu…"
SEARCH_SCOPE = "Đang tìm trong: Tất cả tài liệu"
CHAT_INPUT_KEY = "chat-input"
ORPHAN_NOTICE = "Hội thoại này không còn nữa. Câu hỏi của bạn vẫn được giữ ở ô bên dưới."

logger = logging.getLogger(__name__)


@st.fragment(run_every=1)
def watch_for_answer():
    if answered_box():
        st.rerun()
    if waiting_questions():
        st.caption(STILL_ANSWERING)


def bottom_question(disabled):
    """The question typed at the bottom, or the one of a clicked button; empty when there is none."""
    typed = st.bottom.chat_input(PLACEHOLDER, submit_mode="disable", disabled=disabled, key=CHAT_INPUT_KEY)
    return (typed or take_question() or "").strip()


def load_history_for_view(api, user_id, conversation_id):
    """Read exchanges of the selected conversation from SQLite and merge this session's unsaved transients."""
    if not conversation_id:
        history = list(transient_for(""))
        st.session_state[HISTORY_KEY] = history
        return history, "", False
    try:
        loaded = api.load_conversation(user_id, conversation_id)
    except LookupError:
        typed = st.session_state.get(CHAT_INPUT_KEY) or ""
        pending = take_question()
        question = typed or pending
        move_transients(conversation_id, "")
        select_conversation("")
        history = list(transient_for(""))
        st.session_state[HISTORY_KEY] = history
        if history:
            if pending and not typed:
                queue_question(pending)
            return history, "", False
        if question:
            st.session_state[HERO_INPUT_KEY] = question
            st.session_state.pop(CHAT_INPUT_KEY, None)
            return history, "", True
        return history, "", False
    except Exception:
        logger.exception("Loading conversation %s failed", conversation_id)
        transients = transient_for(conversation_id)
        return merge_exchanges(current_history(), transients), conversation_id, False
    merged = merge_exchanges(loaded.exchanges, transient_for(conversation_id))
    st.session_state[HISTORY_KEY] = merged
    return merged, conversation_id, False


def _prepare_question(start_slot, titles, history, selected_id, open_library, store_error, orphan_notice):
    """Returns (question, handled). handled: start/empty/error screen already rendered; skip the chat loop."""
    has_conversation = bool(history) or bool(selected_id)
    if store_error and not history:
        with start_slot.container():
            st.error(SERVICE_ERROR)
        bottom_question(disabled=True)
        return "", True
    if not titles and not has_conversation:
        render_empty_store(start_slot)
        bottom_question(disabled=True)
        return "", True
    if not has_conversation:
        pending = take_question()
        if not pending:
            if orphan_notice:
                st.info(ORPHAN_NOTICE)
            render_start_screen(start_slot, titles, open_library)
            return "", True
        bottom_question(disabled=False)
        return pending, False
    return bottom_question(disabled=False), False


def list_new_conversation(sidebar_ctx, selected_id, question):
    """Shows a new conversation in the sidebar before the wait; the stored list is only drawn after the answer."""
    if sidebar_ctx is None or selected_id:
        return
    render_starting_conversations(sidebar_ctx.starting_slot, asked_now=question)


def render_chat(api, open_library):
    settle_answered()
    users = demo_users_of(api)
    store_error = False
    try:
        titles = api.document_titles()       # read on every run: the indexing CLI may have added files
    except ServiceError as failure:          # Qdrant is down
        logger.error("Opening the chat page failed: %s %s", failure, failure.hint)
        if not users:
            st.error(SERVICE_ERROR)
            return
        titles, store_error = {}, True
    sidebar_ctx = render_sidebar(api)
    if sidebar_ctx is not None:
        user_id = sidebar_ctx.user_id
        history, selected_id, orphan_notice = load_history_for_view(api, user_id, selected_conversation_id())
        st.session_state[HISTORY_KEY] = history
    else:
        user_id, selected_id, orphan_notice = "", "", False
        history = current_history()

    start_slot = st.empty()
    scroll_slot = st.empty()
    question, handled = _prepare_question(
        start_slot, titles, history, selected_id, open_library, store_error, orphan_notice)
    if not handled:
        if history or question:
            st.caption(SEARCH_SCOPE)
        for exchange in history:
            render_exchange(exchange, titles, api, open_library, user_id=user_id)
        if question:
            list_new_conversation(sidebar_ctx, selected_id, question)
            render_new_exchange(question, history, titles, api, scroll_slot, open_library,
                                user_id=user_id, conversation_id=selected_id)
    if sidebar_ctx is not None:
        render_starting_conversations(sidebar_ctx.starting_slot)
        render_conversation_list(sidebar_ctx.list_slot, api, user_id)
    if not question and (waiting_questions() or answered_box()):
        watch_for_answer()
