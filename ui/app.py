"""Streamlit entry point: streamlit run ui/app.py

Page settings and the menu only; each screen is in views/."""
import streamlit as st

from ui.components.sidebar import render_app_name, render_documents_alert, render_page_sidebar
from ui.config import APP_NAME, STYLE_FILE
from ui.services.connection import connect
from ui.views.chat import render_chat
from ui.views.library import TITLE as LIBRARY_TITLE
from ui.views.library import render_library
from ui.views.report import TITLE as REPORT_TITLE
from ui.views.report import render_report

CHAT_TITLE = "Trợ lý"
LIBRARY_PATH = "tai-lieu"
REPORT_PATH = "bao-cao"
PAGES = {}


def go(name):
    st.switch_page(PAGES[name])


def open_library():
    go("library")


def open_chat():
    go("chat")


def open_report():
    go("report")


def chat_view():
    render_app_name()
    api = connect()
    render_documents_alert(api)
    render_chat(api, open_library)


def library_view():
    render_app_name()
    api = connect()
    render_documents_alert(api)
    render_page_sidebar(api)
    render_library(api, open_chat, open_report)


def report_view():
    render_app_name()
    api = connect()
    render_documents_alert(api)
    render_page_sidebar(api)
    render_report(api, open_library)


def main():
    st.set_page_config(page_title=APP_NAME, page_icon=":material/description:", layout="wide")
    st.html(STYLE_FILE)
    pages = {
        "chat": st.Page(chat_view, title=CHAT_TITLE, icon=":material/forum:", default=True),
        "library": st.Page(library_view, title=LIBRARY_TITLE, icon=":material/folder_open:", url_path=LIBRARY_PATH),
        "report": st.Page(report_view, title=REPORT_TITLE, icon=":material/summarize:", url_path=REPORT_PATH),
    }
    PAGES.clear()
    PAGES.update(pages)
    st.navigation(list(pages.values())).run()


if __name__ == "__main__":      # streamlit run executes the file as __main__
    main()
