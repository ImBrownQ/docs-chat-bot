"""A question the user asks by clicking instead of typing."""
import streamlit as st

from ui.state.session import queue_question, waiting_questions


def main_points_question(document):
    """The quotes matter: retrieval looks inside the document they name."""
    return f"Nội dung chính của “{document}” là gì?"


def queue_suggestion(question):
    """Suggestion click: ignore a click that arrives before the disabled state is drawn."""
    if waiting_questions():
        return
    queue_question(question)


def render_question_button(label, question, key, disabled=False, on_click=queue_question):
    st.button(label, key=key, on_click=on_click, args=(question,), disabled=disabled)
