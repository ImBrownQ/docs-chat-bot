"""Original source files prepared on demand, so a page rerun does not read every file again."""
import streamlit as st

DOWNLOADS_KEY = "source_downloads"


def prepared_downloads():
    return st.session_state.setdefault(DOWNLOADS_KEY, {})


def download_prepared(source):
    return source in prepared_downloads()


def download_content(source):
    return prepared_downloads().get(source)


def prepare_download(source, content):
    prepared_downloads()[source] = content
