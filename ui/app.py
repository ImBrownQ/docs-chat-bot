"""Streamlit entry point: streamlit run ui/app.py

Wiring only: build the Ollama client, the embedder, the chat model, the tables, the converter and the upload lock once for every
session, then route to the chat page or the upload page."""
import threading

import streamlit as st

from generation.ollama_chat import build_chat
from ingestion.documents.converter import build_converter
from ingestion.embedding import build_embedder, build_sparse_embedder
from ingestion.file_status import open_files
from ingestion.models import ParseError
from ingestion.ollama import ollama_client
from ingestion.qdrant import build_client
from ingestion.settings import QA_LOG_PATH, UPLOAD_FOLDER
from ingestion.store import open_chunks
from retrieval.retriever import ChunkRetriever
from ui.chat_page import render_page
from ui.upload_page import TITLE as UPLOAD_TITLE
from ui.upload_page import render_upload_page

CHAT_TITLE = "Hỏi đáp"


@st.cache_resource
def shared_client():
    return ollama_client()


@st.cache_resource
def shared_embedder():
    return build_embedder()


@st.cache_resource
def shared_chat():
    return build_chat()


@st.cache_resource
def shared_store_client():
    return build_client()


@st.cache_resource
def shared_table():
    return open_chunks(shared_store_client(), build_sparse_embedder())


@st.cache_resource
def shared_files_table():
    return open_files(shared_store_client())


@st.cache_resource
def shared_converter():
    """Built the first time the upload page opens, not for chat-only use; Docling then keeps its models loaded."""
    return build_converter()


@st.cache_resource
def shared_upload_lock():
    return threading.Lock()


def chat_view():
    table = shared_table()
    retriever = ChunkRetriever(table=table, embedder=shared_embedder())
    render_page(table, shared_files_table(), retriever, shared_chat(), QA_LOG_PATH)


def upload_view():
    try:
        converter = shared_converter()
    except ParseError as failure:        # Tesseract or its Vietnamese data is missing
        st.error(str(failure))
        return
    client = shared_client()
    render_upload_page(shared_table(), shared_files_table(), client, shared_embedder(), converter,
                       shared_upload_lock(), UPLOAD_FOLDER)


def main():
    pages = [st.Page(chat_view, title=CHAT_TITLE, default=True), st.Page(upload_view, title=UPLOAD_TITLE)]
    st.navigation(pages).run()


if __name__ == "__main__":      # streamlit run executes the file as __main__
    main()
