"""What one browser session remembers, in st.session_state. Widgets keep their own keys."""
import streamlit as st

HISTORY_KEY = "history"
PENDING_KEY = "pending_question"


def current_history():
    """The exchanges, oldest first. Shown only: they never reach the prompt."""
    return st.session_state.setdefault(HISTORY_KEY, [])


def clear_history():
    st.session_state[HISTORY_KEY] = []


def queue_question(question):
    """Button callback: the next run of the chat view asks it."""
    st.session_state[PENDING_KEY] = question


def take_question():
    return st.session_state.pop(PENDING_KEY, None)
