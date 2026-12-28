"""The menu at the bottom of the sidebar on every page: demo account and guide."""
import logging
from functools import partial

import streamlit as st

from ui.state.session import ACTIVE_USER_KEY, USER_KEY, USER_SELECT_KEY, switch_account

ACCOUNT_LABEL = "Tài khoản demo"
DEMO_ACCOUNT_NOTE = "Chọn thủ công, không phải đăng nhập."
NOTE = "Tài liệu được lưu và xử lý trong hệ thống của công ty."
GUIDE_BUTTON = "Hướng dẫn cho người mới"
GUIDE_KEY = "guide-button"
GUIDE_OPEN_KEY = "guide-open"
GUIDE_TEXT = (
    "- Gõ câu hỏi ở trang **Trợ lý**; câu trả lời kèm nguồn để bạn kiểm tra.\n"
    "- Mở **Tài liệu** để thêm file, tóm tắt một tài liệu hoặc chọn nhiều tài liệu để lập báo cáo.\n"
    "- Mở **Báo cáo** để xem, chỉnh báo cáo so sánh và tải file Word.\n"
    "- Bấm **Cuộc trò chuyện mới** khi muốn bắt đầu hỏi lại từ đầu."
)
# style.css targets these.
SLOT_KEY = "sidebar-account"
MENU_KEY_PREFIX = "sidebar-account-menu-"
MENU_COUNT_KEY = "sidebar-account-menu-count"

logger = logging.getLogger(__name__)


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


@st.dialog(GUIDE_BUTTON)
def show_guide():
    st.markdown(GUIDE_TEXT)
    st.caption(NOTE)


def _request_guide():
    """Button callback. A new key draws a fresh, closed menu; the old one would stay open next to the dialog."""
    st.session_state[GUIDE_OPEN_KEY] = True
    st.session_state[MENU_COUNT_KEY] = st.session_state.get(MENU_COUNT_KEY, 0) + 1


def _render_guide_button():
    st.button(GUIDE_BUTTON, key=GUIDE_KEY, type="tertiary", icon=":material/help:", on_click=_request_guide)


def _render_account_selector(users, labels):
    """Selectbox of configured demo accounts; explicitly not an authentication mechanism."""
    chosen = st.selectbox(ACCOUNT_LABEL, [user.user_id for user in users], key=USER_SELECT_KEY,
                          format_func=partial(_user_label, labels))
    if chosen != st.session_state.get(ACTIVE_USER_KEY):
        switch_account(chosen)
    st.caption(DEMO_ACCOUNT_NOTE)
    return chosen


def account_slot():
    return st.sidebar.container(key=SLOT_KEY)


def render_account_menu(slot, users):
    """Returns the active account id, or an empty string without accounts (then only the guide is shown)."""
    if st.session_state.pop(GUIDE_OPEN_KEY, False):
        show_guide()
    if not users:
        with slot:
            _render_guide_button()
        return ""
    ensure_active_user(users)
    labels = {user.user_id: user.display_name for user in users}
    current_name = _user_label(labels, st.session_state[USER_SELECT_KEY])
    menu_key = f"{MENU_KEY_PREFIX}{st.session_state.get(MENU_COUNT_KEY, 0)}"
    with slot, st.popover(current_name, key=menu_key, icon=":material/account_circle:", type="tertiary",
                          width="stretch"):
        user_id = _render_account_selector(users, labels)
        _render_guide_button()
    return user_id
