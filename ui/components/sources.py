"""The sources of an answer: a card per source, an excerpt, the whole passage, the file and a copy button."""
import base64
import re
from pathlib import Path

import streamlit as st

from generation.citations import HEADING_SEPARATOR, LABEL_SEPARATOR, excerpt, page_text
from ui.components.charts.table_data import TABLE_KIND
from ui.components.document_names import display_name

EXCERPT_CHARS = 300
FULL_TEXT_BUTTON = "Xem đoạn gốc"
FULL_TEXT_TITLE = "Đoạn gốc trong tài liệu"
DOWNLOAD_BUTTON = "Tải file gốc"
COPY_BUTTON = "Sao chép"
SOURCES_TITLE = "Nguồn"
ID_SAFE = re.compile(r"[^A-Za-z0-9_-]+")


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


def copy_html(text, key):
    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    element_id = ID_SAFE.sub("-", f"copy-{key}")
    script = (
        "(function(){var b=document.getElementById('" + element_id + "');if(!b)return;"
        "b.addEventListener('click',function(){var raw=atob(b.dataset.text);"
        "var bytes=Uint8Array.from(raw,function(c){return c.charCodeAt(0);});"
        "var text=new TextDecoder().decode(bytes);navigator.clipboard.writeText(text);"
        "b.textContent='" + COPY_BUTTON + " ✓';setTimeout(function(){b.textContent='"
        + COPY_BUTTON + "';},1500);});})();"
    )
    return (f'<button id="{element_id}" class="copy-button" type="button" data-text="{payload}">'
            f'{COPY_BUTTON}</button><script>{script}</script>')


def render_source_actions(number, chunk, record_id, names, load_file):
    left, middle, right = st.columns(3)
    with left:
        if st.button(FULL_TEXT_BUTTON, key=f"full-{record_id}-{number}", width="stretch"):
            show_full_source(number, chunk, names)
    with middle:
        content = load_file(chunk.source) if load_file is not None else None
        if content is None:
            st.button(DOWNLOAD_BUTTON, key=f"download-{record_id}-{number}", disabled=True, width="stretch")
        else:
            st.download_button(DOWNLOAD_BUTTON, data=content, file_name=Path(chunk.source).name,
                               key=f"download-{record_id}-{number}", width="stretch")
    with right:
        st.html(copy_html(chunk.text, f"{record_id}-{number}"), unsafe_allow_javascript=True)


def render_sources(citations, record_id, names, load_file=None):
    st.markdown(f"**{SOURCES_TITLE} ({len(citations)})**")
    for number, chunk in citations:
        with st.container(border=True, key=f"source-{record_id}-{number}"):
            st.markdown(f"**[{number}] {friendly_label(chunk, names)}**")
            st.caption(excerpt(chunk.text, EXCERPT_CHARS))
            render_source_actions(number, chunk, record_id, names, load_file)
