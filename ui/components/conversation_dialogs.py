"""Rename and soft-delete dialogs for the selected conversation."""
import logging

import streamlit as st

from ui.config import SERVICE_ERROR
from ui.services.api_types import InvalidTitleError
from ui.state.session import select_conversation, selected_conversation_id

RENAME_BUTTON = "Đổi tên"
RENAME_KEY = "rename-conversation"
RENAME_DIALOG_TITLE = "Đổi tên hội thoại"
RENAME_INPUT_LABEL = "Tiêu đề hội thoại"
RENAME_INPUT_KEY = "rename-title-input"
RENAME_SAVE_KEY = "rename-save"
RENAME_CANCEL_KEY = "rename-cancel"
RENAME_OPEN_KEY = "rename-dialog-open"
RENAME_SAVE_BUTTON = "Lưu"

DELETE_BUTTON = "Xoá hội thoại"
DELETE_KEY = "delete-conversation"
DELETE_DIALOG_TITLE = "Xoá hội thoại"
DELETE_CONFIRM_BUTTON = "Xác nhận xoá"
DELETE_CONFIRM_KEY = "delete-confirm"
DELETE_CANCEL_KEY = "delete-cancel"
DELETE_OPEN_KEY = "delete-dialog-open"
CANCEL_BUTTON = "Huỷ"
DELETE_TEXT = "Hội thoại này sẽ bị ẩn khỏi danh sách và kết quả tìm kiếm. Bạn có chắc muốn xoá không?"

logger = logging.getLogger(__name__)


def _safe_load_conversation(api, user_id, conversation_id):
    try:
        return api.load_conversation(user_id, conversation_id)
    except Exception as failure:
        logger.info("Conversation %s cannot be loaded: %s", conversation_id, type(failure).__name__)
        return None


def request_rename():
    """Button callback: the next run opens the rename dialog with the stored title."""
    st.session_state.pop(DELETE_OPEN_KEY, None)
    st.session_state.pop(RENAME_INPUT_KEY, None)
    st.session_state[RENAME_OPEN_KEY] = True


def request_delete():
    """Button callback: the next run opens the delete dialog."""
    st.session_state.pop(RENAME_OPEN_KEY, None)
    st.session_state[DELETE_OPEN_KEY] = True


def close_rename_dialog():
    st.session_state[RENAME_OPEN_KEY] = False


def close_delete_dialog():
    st.session_state[DELETE_OPEN_KEY] = False


def _save_rename(api, user_id, conversation_id, title):
    try:
        api.rename_conversation(user_id, conversation_id, title)
    except InvalidTitleError as failure:
        st.error(str(failure))
        return False
    except Exception:
        logger.exception("Renaming conversation %s failed", conversation_id)
        st.error(SERVICE_ERROR)
        return False
    return True


@st.dialog(RENAME_DIALOG_TITLE, on_dismiss=close_rename_dialog)
def open_rename_dialog(api, user_id, conversation_id, current_title):
    title = st.text_input(RENAME_INPUT_LABEL, value=current_title, key=RENAME_INPUT_KEY)
    left, right = st.columns(2)
    with left:
        save = st.button(RENAME_SAVE_BUTTON, key=RENAME_SAVE_KEY, type="primary", width="stretch")
    with right:
        cancel = st.button(CANCEL_BUTTON, key=RENAME_CANCEL_KEY, width="stretch")
    if save and _save_rename(api, user_id, conversation_id, title):
        close_rename_dialog()
        st.rerun()
    if cancel:
        close_rename_dialog()
        st.rerun()


@st.dialog(DELETE_DIALOG_TITLE, on_dismiss=close_delete_dialog)
def open_delete_dialog(api, user_id, conversation_id):
    st.write(DELETE_TEXT)
    left, right = st.columns(2)
    with left:
        confirm = st.button(DELETE_CONFIRM_BUTTON, key=DELETE_CONFIRM_KEY, type="primary", width="stretch")
    with right:
        cancel = st.button(CANCEL_BUTTON, key=DELETE_CANCEL_KEY, width="stretch")
    if confirm:
        try:
            api.delete_conversation(user_id, conversation_id)
        except Exception:
            logger.exception("Deleting conversation %s failed", conversation_id)
            st.error(SERVICE_ERROR)
            return
        close_delete_dialog()
        select_conversation("")
        st.rerun()
    if cancel:
        close_delete_dialog()
        st.rerun()


def _render_open_dialogs(api, user_id):
    selected_id = selected_conversation_id()
    if not selected_id:
        close_rename_dialog()
        close_delete_dialog()
        return
    if st.session_state.get(RENAME_OPEN_KEY):
        loaded = _safe_load_conversation(api, user_id, selected_id)
        if loaded is None:
            close_rename_dialog()
        else:
            open_rename_dialog(api, user_id, selected_id, loaded.conversation.title)
    if st.session_state.get(DELETE_OPEN_KEY):
        open_delete_dialog(api, user_id, selected_id)
