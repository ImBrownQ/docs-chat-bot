"""Streamlit entry point: streamlit run ui/app.py

Wiring only: build the Ollama client, the tables, the converter and the upload lock once for every
session, then route to the chat page or the upload page."""
import threading

import streamlit as st

from generation.ollama_chat import OllamaChat
from ingestion.documents.converter import build_converter
from ingestion.embedding import OllamaEmbedder
from ingestion.file_status import open_files_table
from ingestion.models import ParseError
from ingestion.ollama import ollama_client
from ingestion.settings import DB_PATH, QA_LOG_PATH, UPLOAD_FOLDER
from ingestion.store import open_table
from ui.chat_page import render_page
from ui.upload_page import TITLE as UPLOAD_TITLE
from ui.upload_page import render_upload_page

CHAT_TITLE = "Hỏi đáp"


@st.cache_resource
def shared_client():
    return ollama_client()


@st.cache_resource
def shared_table():
    return open_table(DB_PATH)


@st.cache_resource
def shared_files_table():
    return open_files_table(DB_PATH)


@st.cache_resource
def shared_converter():
    """Built the first time the upload page opens, not for chat-only use; Docling then keeps its models loaded."""
    return build_converter()


@st.cache_resource
def shared_upload_lock():
    return threading.Lock()


def chat_view():
    client = shared_client()
    render_page(shared_table(), shared_files_table(), OllamaEmbedder(client), OllamaChat(client), QA_LOG_PATH)


def upload_view():
    try:
        converter = shared_converter()
    except ParseError as failure:        # Tesseract or its Vietnamese data is missing
        st.error(str(failure))
        return
    client = shared_client()
    render_upload_page(shared_table(), shared_files_table(), client, OllamaEmbedder(client), converter,
                       shared_upload_lock(), UPLOAD_FOLDER)


def main():
    pages = [st.Page(chat_view, title=CHAT_TITLE, default=True), st.Page(upload_view, title=UPLOAD_TITLE)]
    st.navigation(pages).run()


if __name__ == "__main__":      # streamlit run executes the file as __main__
    main()
