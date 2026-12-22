"""A question the user asks by clicking instead of typing."""
import streamlit as st

from ui.state.session import queue_question


def main_points_question(document):
    """The quotes matter: retrieval looks inside the document they name."""
    return f"Nội dung chính của “{document}” là gì?"


def render_question_button(label, question, key):
    st.button(label, key=key, on_click=queue_question, args=(question,))
