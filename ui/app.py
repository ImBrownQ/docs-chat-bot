"""Streamlit entry point: streamlit run ui/app.py

Page settings and the menu only; each screen is in views/."""
import streamlit as st

from ui.config import APP_NAME, STYLE_FILE
from ui.services.connection import connect
from ui.views.chat import render_chat
from ui.views.documents import TITLE as DOCUMENTS_TITLE
from ui.views.documents import render_documents

CHAT_TITLE = "Trợ lý"


def chat_view():
    render_chat(connect())


def upload_view():
    render_documents(connect())


def main():
    st.set_page_config(page_title=APP_NAME, page_icon=":material/description:", layout="centered")
    st.html(STYLE_FILE)
    pages = [st.Page(chat_view, title=CHAT_TITLE, icon=":material/forum:", default=True),
             st.Page(upload_view, title=DOCUMENTS_TITLE, icon=":material/upload_file:")]
    st.navigation(pages).run()


if __name__ == "__main__":      # streamlit run executes the file as __main__
    main()
