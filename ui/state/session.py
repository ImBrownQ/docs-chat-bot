"""What one browser session remembers, in st.session_state. Widgets keep their own keys.

SQLite is the store of saved conversations; session state holds the selected account/conversation,
a queued question, widget state and unsaved transient exchanges."""
import uuid
from dataclasses import dataclass, replace
from typing import Any

import streamlit as st

from ui.state.selection import clear_selection

HISTORY_KEY = "history"
PENDING_KEY = "pending_question"
USER_KEY = "user_id"
ACTIVE_USER_KEY = "active_user_id"
CONVERSATION_KEY = "conversation_id"
TRANSIENT_KEY = "transient_exchanges"
USER_SELECT_KEY = "demo-user-select"
SEARCH_KEY = "conversation-search"
SEARCH_OPEN_KEY = "conversation-search-open"
LOAD_GENERATION_KEY = "conversation_load_generation"

RATING_PREFIX = "rating-value-"
CHART_SAVE_PREFIX = "chart-saved-"
DIALOG_KEYS = ("rename-dialog-open", "delete-dialog-open")
ANSWERED_KEY = "answered_exchanges"
WAITING_KEY = "waiting_questions"
STARTING_KEY = "starting_conversations"
UPLOAD_DIALOG_OPEN_KEY = "upload-dialog-open"


@dataclass(frozen=True)
class AnsweredExchange:
    exchange: Any
    asked_in: str
    generation: int
    from_library: bool = False


@dataclass(frozen=True)
class WaitingHandle:
    token: str
    waiting: list
    starting: dict


def current_history():
    """The exchanges currently shown, oldest first. Saved history is read back from SQLite."""
    return st.session_state.setdefault(HISTORY_KEY, [])


def queue_question(question):
    """Button callback: the next run of the chat view asks it."""
    st.session_state[PENDING_KEY] = question


def queued_question():
    """The queued question, read without removing it."""
    return st.session_state.get(PENDING_KEY)


def take_question():
    return st.session_state.pop(PENDING_KEY, None)


def current_user_id():
    return st.session_state.get(USER_KEY, "")


def selected_conversation_id():
    return st.session_state.get(CONVERSATION_KEY, "")


def _drop_prefixed(prefix):
    keys = [key for key in list(st.session_state.keys()) if isinstance(key, str) and key.startswith(prefix)]
    for key in keys:
        st.session_state.pop(key, None)


def _bump_generation():
    st.session_state[LOAD_GENERATION_KEY] = st.session_state.get(LOAD_GENERATION_KEY, 0) + 1


def _clear_view_state():
    reset_upload_dialog_open()
    st.session_state[HISTORY_KEY] = []
    st.session_state[CONVERSATION_KEY] = ""
    st.session_state.pop(PENDING_KEY, None)
    for key in DIALOG_KEYS:
        st.session_state.pop(key, None)
    _drop_prefixed(CHART_SAVE_PREFIX)
    _bump_generation()


def start_new_conversation():
    """Leave the current conversation without touching rows in SQLite or creating an empty one."""
    _clear_view_state()
    remaining = [item for item in st.session_state.get(TRANSIENT_KEY, []) if item.conversation_id]
    st.session_state[TRANSIENT_KEY] = remaining


def select_conversation(conversation_id):
    _clear_view_state()
    st.session_state[CONVERSATION_KEY] = conversation_id


def load_generation():
    return st.session_state.get(LOAD_GENERATION_KEY, 0)


def answered_box():
    return st.session_state.setdefault(ANSWERED_KEY, [])


def waiting_questions():
    return st.session_state.setdefault(WAITING_KEY, [])


def upload_dialog_open():
    return bool(st.session_state.get(UPLOAD_DIALOG_OPEN_KEY, False))


def mark_upload_dialog_open(is_open):
    st.session_state[UPLOAD_DIALOG_OPEN_KEY] = is_open


def reset_upload_dialog_open():
    st.session_state.pop(UPLOAD_DIALOG_OPEN_KEY, None)


def starting_conversations():
    """{waiting token: first question} of conversations that are stored only once answered."""
    return st.session_state.setdefault(STARTING_KEY, {})


def begin_waiting(first_question=""):
    waiting = waiting_questions()
    starting = starting_conversations()
    token = uuid.uuid4().hex
    waiting.append(token)
    if first_question:
        starting[token] = first_question
    return WaitingHandle(token=token, waiting=waiting, starting=starting)


def end_waiting(handle):
    if handle.token in handle.waiting:
        handle.waiting.remove(handle.token)
    handle.starting.pop(handle.token, None)


def switch_account(user_id):
    """Switch demo account: drop selection, pending question, transients and per-user widget leftovers."""
    st.session_state[USER_KEY] = user_id
    st.session_state[ACTIVE_USER_KEY] = user_id
    _clear_view_state()
    st.session_state[TRANSIENT_KEY] = []
    st.session_state[SEARCH_KEY] = ""
    _drop_prefixed(RATING_PREFIX)
    clear_selection()
    st.session_state.pop(ANSWERED_KEY, None)
    st.session_state.pop(WAITING_KEY, None)
    st.session_state.pop(STARTING_KEY, None)


def transient_for(conversation_id):
    items = st.session_state.get(TRANSIENT_KEY, [])
    return [item for item in items if item.conversation_id == conversation_id]


def add_transient(exchange, fallback_conversation_id=""):
    """Remember an exchange that was not saved to SQLite, scoped to its target conversation."""
    if exchange.exchange_id:
        return
    target = exchange.conversation_id or fallback_conversation_id or ""
    item = exchange if exchange.conversation_id == target else replace(exchange, conversation_id=target)
    transients = st.session_state.setdefault(TRANSIENT_KEY, [])
    for existing in transients:
        if existing.record_id == item.record_id:
            return
    transients.append(item)


def move_transients(old_id, new_id):
    """Unsaved exchanges follow their conversation when it gets an id, or lose it when it is deleted."""
    items = st.session_state.get(TRANSIENT_KEY, [])
    moved = [replace(item, conversation_id=new_id) if item.conversation_id == old_id else item
             for item in items]
    st.session_state[TRANSIENT_KEY] = moved


def replace_history_exchange(exchange):
    history = list(st.session_state.get(HISTORY_KEY, []))
    for index, item in enumerate(history):
        if item.exchange_id and item.exchange_id == exchange.exchange_id:
            history[index] = exchange
            break
        if item.record_id == exchange.record_id:
            history[index] = exchange
            break
    st.session_state[HISTORY_KEY] = history


def update_exchange_charts(exchange_id, charts):
    if not exchange_id:
        return
    history = list(st.session_state.get(HISTORY_KEY, []))
    changed = False
    for index, item in enumerate(history):
        if item.exchange_id == exchange_id:
            history[index] = replace(item, charts=tuple(charts))
            changed = True
    if changed:
        st.session_state[HISTORY_KEY] = history


def settle_answered():
    """Apply answers whose run was interrupted, and drop each handled item from the session list."""
    box = answered_box()
    current_generation = load_generation()
    for item in list(box):
        exchange = item.exchange
        target = exchange.conversation_id or item.asked_in
        generation_matches = item.generation == current_generation
        if generation_matches and target:
            if target != item.asked_in:
                move_transients(item.asked_in, target)
            st.session_state[CONVERSATION_KEY] = target
        if not exchange.exchange_id:
            if target or generation_matches:
                add_transient(exchange, target)
        box.remove(item)
