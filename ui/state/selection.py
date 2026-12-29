"""The documents picked in the library, kept in this session."""
import streamlit as st

SELECTED_KEY = "report_sources"


def selected_sources():
    return st.session_state.setdefault(SELECTED_KEY, [])


def toggle_source(source, chosen):
    sources = selected_sources()
    if chosen and source not in sources:
        sources.append(source)
    elif not chosen and source in sources:
        sources.remove(source)


def clear_selection():
    st.session_state.pop(SELECTED_KEY, None)
