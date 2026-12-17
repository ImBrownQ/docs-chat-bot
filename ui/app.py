"""Streamlit entry point: streamlit run ui/app.py

Wiring only: build the Ollama client and the table once for every session, then draw the page."""
import streamlit as st

from generation.ollama_chat import OllamaChat
from ingestion.embedding import OllamaEmbedder
from ingestion.file_status import open_files_table
from ingestion.ollama import ollama_client
from ingestion.settings import DB_PATH, QA_LOG_PATH
from ingestion.store import open_table
from ui.chat_page import render_page


@st.cache_resource
def shared_client():
    return ollama_client()


@st.cache_resource
def shared_table():
    return open_table(DB_PATH)


@st.cache_resource
def shared_files_table():
    return open_files_table(DB_PATH)


def main():
    client = shared_client()
    render_page(shared_table(), shared_files_table(), OllamaEmbedder(client), OllamaChat(client), QA_LOG_PATH)


if __name__ == "__main__":      # streamlit run executes the file as __main__
    main()
