"""The sidebar parts shared by every page, and the chat screen's own sidebar."""
import streamlit as st

from ui.components.conversations import (
    NEW_CHAT_BUTTON,
    NEW_CHAT_KEY,
    SidebarContext,
    demo_users_of,
    render_account_selector,
    render_conversation_controls,
)
from ui.components.file_warnings import render_file_warnings
from ui.config import APP_NAME
from ui.state.session import start_new_conversation

NOTE = "Tài liệu được lưu và xử lý trong hệ thống của công ty."
GUIDE_BUTTON = "Hướng dẫn cho người mới"
GUIDE_KEY = "guide-button"
GUIDE_TEXT = (
    "- Gõ câu hỏi ở trang **Trợ lý**; câu trả lời kèm nguồn để bạn kiểm tra.\n"
    "- Mở **Tài liệu** để thêm file, tóm tắt một tài liệu hoặc chọn nhiều tài liệu để lập báo cáo.\n"
    "- Mở **Báo cáo** để xem, chỉnh báo cáo so sánh và tải file Word.\n"
    "- Bấm **Cuộc trò chuyện mới** khi muốn bắt đầu hỏi lại từ đầu."
)


@st.dialog(GUIDE_BUTTON)
def show_guide():
    st.markdown(GUIDE_TEXT)


def render_app_sidebar():
    """App name, note and guide, shown on all three pages."""
    with st.sidebar:
        st.markdown(f'<div class="app-brand">{APP_NAME}</div>', unsafe_allow_html=True)
        st.markdown(NOTE)
        if st.button(GUIDE_BUTTON, key=GUIDE_KEY, type="tertiary"):
            show_guide()


def render_sidebar(names, statuses, api=None):
    """The chat screen's sidebar. With a conversation backend, adds account and conversation controls."""
    users = demo_users_of(api)
    if not users:
        with st.sidebar:
            st.button(NEW_CHAT_BUTTON, key=NEW_CHAT_KEY, icon=":material/add_comment:",
                      on_click=start_new_conversation, width="stretch")
            with st.expander(f"Tài liệu ({len(names)})"):
                for name in sorted(names.values(), key=str.casefold):
                    st.caption(name)
            render_file_warnings(statuses, names)
        return None

    user_id = render_account_selector(users)
    list_slot = render_conversation_controls(api, user_id)
    with st.sidebar:
        with st.expander(f"Tài liệu ({len(names)})"):
            for name in sorted(names.values(), key=str.casefold):
                st.caption(name)
        render_file_warnings(statuses, names)
    return SidebarContext(user_id=user_id, list_slot=list_slot)
