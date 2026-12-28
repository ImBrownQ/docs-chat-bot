"""Build the ApiClient. What it holds is shared by every session and built once per server (st.cache_resource)."""
import logging
import threading

import streamlit as st

from conversations.service import ConversationService
from conversations.settings import CONVERSATION_DB_PATH, DEMO_USERS
from conversations.store import ConversationStore
from generation.ollama_chat import build_chat
from ingestion.documents.converter import build_converter
from ingestion.embedding import build_embedder, build_sparse_embedder
from ingestion.file_status import open_files
from ingestion.ollama import ollama_client
from ingestion.qdrant import build_client
from ingestion.settings import QA_LOG_PATH, UPLOAD_FOLDER
from ingestion.store import open_chunks
from retrieval.rerank import build_retriever
from ui.services.api_client import ApiClient
from ui.services.conversation_service import ConversationClient

logger = logging.getLogger(__name__)


@st.cache_resource
def shared_ollama():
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


@st.cache_resource
def shared_conversations():
    return ConversationClient(ConversationService(ConversationStore(CONVERSATION_DB_PATH), DEMO_USERS))


def conversations_or_none():
    """History is optional: the app still answers, lists files and builds reports without it."""
    try:
        return shared_conversations()
    except Exception:
        logger.exception("Opening the conversation database failed; running without history")
        return None


def connect():
    table = shared_table()
    embedder = shared_embedder()
    return ApiClient(
        table=table,
        files_table=shared_files_table(),
        retriever=build_retriever(table, embedder),
        chat=shared_chat(),
        log_path=QA_LOG_PATH,
        ollama=shared_ollama(),
        embedder=embedder,
        load_converter=shared_converter,
        upload_lock=shared_upload_lock(),
        upload_folder=UPLOAD_FOLDER,
        conversations=conversations_or_none(),
    )
