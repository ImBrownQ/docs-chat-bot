"""The sources of an answer: a card per source, an excerpt, the whole passage and the original file."""
from pathlib import Path

import streamlit as st

from generation.citations import HEADING_SEPARATOR, LABEL_SEPARATOR, excerpt, page_text
from ui.components.charts.table_data import TABLE_KIND, table_rows
from ui.components.document_names import display_name
from ui.state.downloads import download_content, download_prepared, prepare_download

EXCERPT_CHARS = 300
PREVIEW_ROWS = 3
FULL_TEXT_BUTTON = "Xem đoạn gốc"
FULL_TEXT_TITLE = "Đoạn gốc trong tài liệu"
DOWNLOAD_BUTTON = "Tải file gốc"
FILE_MISSING_NOTE = "Không tìm thấy file gốc trên máy."
SOURCES_TITLE = "Nguồn"


def friendly_label(chunk, names):
    parts = [display_name(chunk.source, names)]
    if chunk.pages:
        parts.append(page_text(chunk.pages))
    if chunk.heading_path:
        parts.append(HEADING_SEPARATOR.join(chunk.heading_path))
    return LABEL_SEPARATOR.join(parts)


def source_excerpt(chunk):
    if TABLE_KIND in chunk.element_kinds:
        rows = table_rows(chunk.text)
        lines = [" — ".join(cell for cell in row if cell) for row in rows[:PREVIEW_ROWS]]
        if lines:
            return excerpt(" / ".join(lines), EXCERPT_CHARS)
    return excerpt(chunk.text, EXCERPT_CHARS)


@st.dialog(FULL_TEXT_TITLE, width="large")
def show_full_source(number, chunk, names):
    st.caption(f"[{number}] {friendly_label(chunk, names)}")
    st.caption(f"Tên file: `{chunk.source.rsplit('/', 1)[-1]}`")
    if TABLE_KIND in chunk.element_kinds:
        st.markdown(chunk.text)      # a table chunk is markdown
        return
    st.text(chunk.text)              # prose as typed: markdown would turn "$...$" into LaTeX, "~" into strikethrough


def render_download(number, chunk, record_id, load_file):
    download_key = f"download-{record_id}-{number}"
    if download_prepared(chunk.source):
        content = download_content(chunk.source)
        if content is None:
            st.button(DOWNLOAD_BUTTON, key=download_key, disabled=True, width="stretch")
            st.caption(FILE_MISSING_NOTE)
            return
        st.download_button(DOWNLOAD_BUTTON, data=content, file_name=Path(chunk.source).name, key=download_key,
                           width="stretch")
        return
    prepare_key = f"prepare-download-{record_id}-{number}"
    if st.button(DOWNLOAD_BUTTON, key=prepare_key, width="stretch"):
        content = load_file(chunk.source) if load_file is not None else None
        prepare_download(chunk.source, content)
        st.rerun()


@st.fragment
def render_source_actions(number, chunk, record_id, names, load_file):
    left, right = st.columns(2)
    with left:
        if st.button(FULL_TEXT_BUTTON, key=f"full-{record_id}-{number}", width="stretch"):
            show_full_source(number, chunk, names)
    with right:
        render_download(number, chunk, record_id, load_file)


def render_sources(citations, record_id, names, load_file=None):
    st.markdown(f"**{SOURCES_TITLE} ({len(citations)})**")
    for number, chunk in citations:
        with st.container(border=True, key=f"source-{record_id}-{number}"):
            st.markdown(f"**[{number}] {friendly_label(chunk, names)}**")
            st.caption(source_excerpt(chunk))
            render_source_actions(number, chunk, record_id, names, load_file)
