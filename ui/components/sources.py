"""The sources of an answer: where each one is, an excerpt, and the whole passage in a dialog."""
import streamlit as st

from generation.citations import HEADING_SEPARATOR, LABEL_SEPARATOR, excerpt, page_text
from ui.components.charts.table_data import TABLE_KIND
from ui.components.document_names import display_name

EXCERPT_CHARS = 300
FULL_TEXT_BUTTON = "Xem đoạn gốc"
FULL_TEXT_TITLE = "Đoạn gốc trong tài liệu"


def friendly_label(chunk, names):
    parts = [display_name(chunk.source, names)]
    if chunk.pages:
        parts.append(page_text(chunk.pages))
    if chunk.heading_path:
        parts.append(HEADING_SEPARATOR.join(chunk.heading_path))
    return LABEL_SEPARATOR.join(parts)


@st.dialog(FULL_TEXT_TITLE, width="large")
def show_full_source(number, chunk, names):
    st.caption(f"[{number}] {friendly_label(chunk, names)}")
    st.caption(f"Tên file: `{chunk.source.rsplit('/', 1)[-1]}`")
    if TABLE_KIND in chunk.element_kinds:
        st.markdown(chunk.text)      # a table chunk is markdown
        return
    st.text(chunk.text)              # prose as typed: markdown would turn "$...$" into LaTeX, "~" into strikethrough


def render_sources(citations, record_id, names):
    with st.expander(f"Nguồn ({len(citations)})"):
        for number, chunk in citations:
            st.markdown(f"**[{number}] {friendly_label(chunk, names)}**")
            st.caption(excerpt(chunk.text, EXCERPT_CHARS))
            # numbers are unique within an answer, record ids across answers
            if st.button(FULL_TEXT_BUTTON, key=f"full-{record_id}-{number}"):
                show_full_source(number, chunk, names)
