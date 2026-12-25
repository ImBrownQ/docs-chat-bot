"""Sidebar controls for demo accounts and stored conversations (list, new, rename, soft delete, search)."""
import logging
from functools import partial
from typing import Any, NamedTuple

import streamlit as st

from ui.components.conversation_dialogs import (
    DELETE_BUTTON,
    DELETE_KEY,
    DELETE_OPEN_KEY,
    RENAME_BUTTON,
    RENAME_INPUT_KEY,
    RENAME_KEY,
    RENAME_OPEN_KEY,
    _render_open_dialogs,
)
from ui.config import SERVICE_ERROR
from ui.state.session import (
    ACTIVE_USER_KEY,
    SEARCH_KEY,
    USER_KEY,
    USER_SELECT_KEY,
    select_conversation,
    selected_conversation_id,
    start_new_conversation,
    switch_account,
)

ACCOUNT_LABEL = "Tài khoản demo"
DEMO_ACCOUNT_NOTE = "Tài khoản demo: chọn thủ công từ danh sách có sẵn, không phải đăng nhập hay xác thực bảo mật."
NEW_CHAT_BUTTON = "Cuộc trò chuyện mới"
NEW_CHAT_KEY = "new-chat"
SEARCH_LABEL = "Tìm hội thoại"
SEARCH_PLACEHOLDER = "Tìm hội thoại"
NO_SEARCH_RESULTS = "Không tìm thấy hội thoại phù hợp."
NO_CONVERSATIONS = "Chưa có hội thoại nào."

CONVERSATION_KEY_PREFIX = "conversation-"

logger = logging.getLogger(__name__)


class SidebarContext(NamedTuple):
    user_id: str
    list_slot: Any


def demo_users_of(api):
    if api is None:
        return ()
    try:
        return tuple(api.demo_users() or ())
    except Exception:
        logger.exception("Reading configured demo users failed")
        return ()


def _user_label(labels, user_id):
    return labels.get(user_id, user_id)


def ensure_active_user(users):
    user_ids = [user.user_id for user in users]
    active = st.session_state.get(ACTIVE_USER_KEY)
    requested = st.session_state.get(USER_KEY)
    if active not in user_ids:
        initial = requested if requested in user_ids else user_ids[0]
        st.session_state[ACTIVE_USER_KEY] = initial
        st.session_state[USER_KEY] = initial
        st.session_state[USER_SELECT_KEY] = initial
        return initial
    if requested in user_ids and requested != active:
        switch_account(requested)
        st.session_state[USER_SELECT_KEY] = requested
        return requested
    if st.session_state.get(USER_SELECT_KEY) not in user_ids:
        st.session_state[USER_SELECT_KEY] = active
    return active


def render_account_selector(users):
    """Selectbox of configured demo accounts; explicitly not an authentication mechanism."""
    ensure_active_user(users)
    labels = {user.user_id: user.display_name for user in users}
    with st.sidebar:
        chosen = st.selectbox(ACCOUNT_LABEL, [user.user_id for user in users], key=USER_SELECT_KEY,
                              format_func=partial(_user_label, labels))
        if chosen != st.session_state.get(ACTIVE_USER_KEY):
            switch_account(chosen)
        st.caption(DEMO_ACCOUNT_NOTE)
    return chosen


def render_conversation_controls(api, user_id):
    """New-chat button, search box, selected-conversation actions and the conversation list placeholder."""
    with st.sidebar:
        st.button(NEW_CHAT_BUTTON, key=NEW_CHAT_KEY, icon=":material/add_comment:", on_click=start_new_conversation,
                  width="stretch")
        st.text_input(SEARCH_LABEL, placeholder=SEARCH_PLACEHOLDER, key=SEARCH_KEY)
        selected_id = selected_conversation_id()
        left, right = st.columns(2)
        with left:
            rename_clicked = st.button(RENAME_BUTTON, key=RENAME_KEY, disabled=not selected_id, width="stretch")
        with right:
            delete_clicked = st.button(DELETE_BUTTON, key=DELETE_KEY, disabled=not selected_id, width="stretch")
        if rename_clicked:
            st.session_state.pop(DELETE_OPEN_KEY, None)
            st.session_state.pop(RENAME_INPUT_KEY, None)
            st.session_state[RENAME_OPEN_KEY] = True
        if delete_clicked:
            st.session_state.pop(RENAME_OPEN_KEY, None)
            st.session_state[DELETE_OPEN_KEY] = True
        list_slot = st.container()
    _render_open_dialogs(api, user_id)
    return list_slot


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
            active = item.id == selected_id
            st.button(
                item.title, key=f"{CONVERSATION_KEY_PREFIX}{item.id}",
                icon=":material/forum:" if active else ":material/chat:",
                type="primary" if active else "secondary", width="stretch",
                on_click=_open_conversation_callback, args=(item.id,),
            )
