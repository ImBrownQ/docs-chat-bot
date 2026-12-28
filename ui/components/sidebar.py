"""The sidebar parts shared by every page, and the chat screen's own sidebar.

The sidebar only holds what moves the user around: pages, conversations and the account menu."""
import logging

import streamlit as st

from ui.components.account import account_slot, demo_users_of, render_account_menu
from ui.components.conversations import render_conversation_controls, render_new_chat_button
from ui.config import APP_NAME
from ui.services.api_client import ServiceError

ALERT_CLASS = "documents-alert"

logger = logging.getLogger(__name__)


def render_app_name():
    """Shown on all three pages, before the services connect. style.css places it above the page menu."""
    with st.sidebar:
        st.markdown(f'<div class="app-brand">{APP_NAME}</div>', unsafe_allow_html=True)


def render_documents_alert(api):
    """Marks the library in the page menu when a file needs checking; the library page says what to do."""
    try:
        statuses = api.documents_to_check()
    except ServiceError as failure:          # the page itself reports that Qdrant is down
        logger.info("Reading files to check failed: %s", failure)
        return
    if statuses:
        with st.sidebar:
            st.markdown(f'<span class="{ALERT_CLASS}"></span>', unsafe_allow_html=True)


def render_page_sidebar(api):
    """The sidebar of the library and report pages."""
    render_account_menu(account_slot(), demo_users_of(api))


def render_sidebar(api):
    """The chat screen's sidebar. With a conversation backend, adds the conversation controls."""
    users = demo_users_of(api)
    controls_slot = st.sidebar.container()
    # Drawn last but run first: switching account clears the search text, which Streamlit forbids
    # once the search box exists in the same run.
    user_id = render_account_menu(account_slot(), users)
    if not users:
        with controls_slot:
            render_new_chat_button()
        return None
    return render_conversation_controls(controls_slot, api, user_id)
