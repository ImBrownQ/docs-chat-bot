"""Sidebar controls for stored conversations (list, new, rename, soft delete, search)."""
import html
import logging
from typing import Any, NamedTuple

import streamlit as st

from ui.components.conversation_dialogs import (
    DELETE_BUTTON,
    DELETE_KEY,
    RENAME_BUTTON,
    RENAME_KEY,
    _render_open_dialogs,
    request_delete,
    request_rename,
)
from ui.config import SERVICE_ERROR
from ui.state.session import (
    SEARCH_KEY,
    SEARCH_OPEN_KEY,
    select_conversation,
    selected_conversation_id,
    start_new_conversation,
    starting_conversations,
)

NEW_CHAT_BUTTON = "Cuộc trò chuyện mới"
NEW_CHAT_KEY = "new-chat"
SEARCH_LABEL = "Tìm hội thoại"
SEARCH_PLACEHOLDER = "Tìm hội thoại"
CLOSE_SEARCH_LABEL = "Đóng tìm kiếm"
SEARCH_TOGGLE_KEY = "sidebar-search-toggle"
NO_SEARCH_RESULTS = "Không tìm thấy hội thoại phù hợp."
NO_CONVERSATIONS = "Chưa có hội thoại nào."

TITLE_FITS_CHARS = 24       # longer titles may be cut in the default sidebar width, so they get a tooltip
LIST_TITLE = "Hội thoại"
ACTIONS_LABEL = "Tuỳ chọn hội thoại"

CONVERSATION_KEY_PREFIX = "conversation-"
# style.css targets these; they must not start with CONVERSATION_KEY_PREFIX.
LIST_HEADER_KEY = "sidebar-chats-header"
LIST_KEY = "sidebar-chats"
ACTIVE_ROW_KEY = "sidebar-active-chat"
ACTIONS_KEY_PREFIX = "sidebar-chat-actions-"
ACTIONS_COUNT_KEY = "sidebar-chat-actions-count"

logger = logging.getLogger(__name__)


class SidebarContext(NamedTuple):
    user_id: str
    list_slot: Any
    starting_slot: Any


def render_new_chat_button():
    st.button(NEW_CHAT_BUTTON, key=NEW_CHAT_KEY, icon=":material/add_comment:", on_click=start_new_conversation,
              width="stretch")


def _toggle_search():
    """Button callback. Closing also drops the search text, so the list is never filtered by a hidden box."""
    st.session_state[SEARCH_OPEN_KEY] = not st.session_state.get(SEARCH_OPEN_KEY, False)
    st.session_state[SEARCH_KEY] = ""


def _render_list_header():
    """The list title with its search button, and the search box while it is open."""
    search_open = st.session_state.get(SEARCH_OPEN_KEY, False)
    with st.container(key=LIST_HEADER_KEY, horizontal=True, wrap=False, vertical_alignment="center", gap=None):
        st.markdown(f"**{LIST_TITLE}**")
        st.button(CLOSE_SEARCH_LABEL if search_open else SEARCH_LABEL, key=SEARCH_TOGGLE_KEY, type="tertiary",
                  icon=":material/close:" if search_open else ":material/search:", on_click=_toggle_search)
    if search_open:
        st.text_input(SEARCH_LABEL, placeholder=SEARCH_PLACEHOLDER, key=SEARCH_KEY, icon=":material/search:",
                      label_visibility="collapsed")


def render_conversation_controls(slot, api, user_id):
    """New-chat button, search and the placeholders of the conversation list."""
    with slot:
        render_new_chat_button()
        _render_list_header()
        list_slot = st.container(key=LIST_KEY, gap=None)
        starting_slot = list_slot.empty()
    _render_open_dialogs(api, user_id)
    return SidebarContext(user_id=user_id, list_slot=list_slot, starting_slot=starting_slot)


def _starting_row(question, active):
    css_class = "starting-chat starting-chat-active" if active else "starting-chat"
    return f'<div class="{css_class}">{html.escape(question)}</div>'


def render_starting_conversations(starting_slot, asked_now=""):
    """Conversations still waiting for their first answer; asked_now is the one this run is about to answer."""
    rows = [_starting_row(asked_now, active=True)] if asked_now else []
    for question in reversed(starting_conversations().values()):
        rows.append(_starting_row(question, active=False))
    if rows:
        starting_slot.html("".join(rows))
    else:
        starting_slot.empty()


def _read_list(api, user_id, query):
    try:
        if query.strip():
            return api.search_conversations(user_id, query)
        return api.list_conversations(user_id)
    except Exception:
        logger.exception("Reading conversations for user %s failed", user_id)
        return None


def _open_conversation_callback(conversation_id):
    select_conversation(conversation_id)


def _render_conversation_button(item, active):
    may_be_cut = len(item.title) > TITLE_FITS_CHARS
    st.button(
        item.title, key=f"{CONVERSATION_KEY_PREFIX}{item.id}", wrap=False,
        help=item.title if may_be_cut else None,
        type="primary" if active else "secondary", width="stretch",
        on_click=_open_conversation_callback, args=(item.id,),
    )


def _choose_action(open_dialog):
    """Menu callback. A new key draws a fresh, closed menu; the old one would stay open next to the dialog."""
    st.session_state[ACTIONS_COUNT_KEY] = st.session_state.get(ACTIONS_COUNT_KEY, 0) + 1
    open_dialog()


def _render_active_row(item):
    """The open conversation, with its rename and delete menu."""
    actions_key = f"{ACTIONS_KEY_PREFIX}{st.session_state.get(ACTIONS_COUNT_KEY, 0)}"
    with st.container(key=ACTIVE_ROW_KEY, horizontal=True, wrap=False, vertical_alignment="center", gap=None):
        _render_conversation_button(item, active=True)
        with st.popover(ACTIONS_LABEL, key=actions_key, icon=":material/more_horiz:", type="tertiary"):
            st.button(RENAME_BUTTON, key=RENAME_KEY, icon=":material/edit:", type="tertiary",
                      on_click=_choose_action, args=(request_rename,))
            st.button(DELETE_BUTTON, key=DELETE_KEY, icon=":material/delete:", type="tertiary",
                      on_click=_choose_action, args=(request_delete,))


def render_conversation_list(list_slot, api, user_id):
    """Draw conversation buttons from SQLite (or search) into the sidebar container, once per run."""
    query = st.session_state.get(SEARCH_KEY, "") or ""
    items = _read_list(api, user_id, query)
    selected_id = selected_conversation_id()
    with list_slot:
        if items is None:
            st.info(SERVICE_ERROR)
            return
        if not items:
            if query.strip():
                st.info(NO_SEARCH_RESULTS)
            else:
                st.caption(NO_CONVERSATIONS)
            return
        for item in items:
            if item.id == selected_id:
                _render_active_row(item)
            else:
                _render_conversation_button(item, active=False)
