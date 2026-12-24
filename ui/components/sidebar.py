"""The sidebar parts shared by every page, and the chat screen's own new-chat and document list."""
import streamlit as st

from ui.components.file_warnings import render_file_warnings
from ui.config import APP_NAME
from ui.state.session import clear_history

NEW_CHAT_BUTTON = "Cuộc trò chuyện mới"
NEW_CHAT_KEY = "new-chat"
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


def render_sidebar(names, statuses):
    """The chat screen's own sidebar parts."""
    with st.sidebar:
        st.button(NEW_CHAT_BUTTON, key=NEW_CHAT_KEY, icon=":material/add_comment:", on_click=clear_history,
                  width="stretch")
        with st.expander(f"Tài liệu ({len(names)})"):
            for name in sorted(names.values(), key=str.casefold):
                st.caption(name)
        render_file_warnings(statuses, names)
