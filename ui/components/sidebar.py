"""The chat screen's sidebar: a new chat, the documents by name, the files to check."""
import streamlit as st

from ui.components.file_warnings import render_file_warnings
from ui.state.session import clear_history

NEW_CHAT_BUTTON = "Cuộc trò chuyện mới"
NEW_CHAT_KEY = "new-chat"


def render_sidebar(names, statuses):
    with st.sidebar:
        st.button(NEW_CHAT_BUTTON, key=NEW_CHAT_KEY, icon=":material/add_comment:", on_click=clear_history,
                  width="stretch")
        with st.expander(f"Tài liệu ({len(names)})"):
            for name in sorted(names.values(), key=str.casefold):
                st.caption(name)
        render_file_warnings(statuses, names)
