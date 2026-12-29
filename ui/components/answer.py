"""Draw one answer: its text, sources, charts from the source tables, and a way on when nothing was found."""
import streamlit as st

from generation.answer import DIRECT_REPLY_NOTE
from ui.components.charts.maker import render_chart_maker
from ui.components.document_names import display_name
from ui.components.reply_context import ReplyContext
from ui.components.sources import render_sources
from ui.components.suggested_question import main_points_question, render_question_button
from ui.services.chart_sources import TABLE_KIND, asks_for_chart

NO_CITATION_WARNING = "Câu trả lời này chưa có nguồn. Hãy kiểm tra lại với tài liệu gốc trước khi dùng."
NOT_FOUND_TIP = "Bạn thử nêu rõ tên tài liệu, mã căn hoặc tên dự án, hoặc hỏi về một trong các tài liệu gần nhất:"
MAX_SUGGESTIONS = 3


def cited_table_chunks(numbered, answer, names, table_chunks):
    """Tables of the cited chunks only, keeping every part of a cited logical table with its citation number."""
    candidates = tuple(table_chunks) if table_chunks else tuple(
        chunk for chunk in answer.chunks if TABLE_KIND in chunk.element_kinds)
    tables = []
    seen_tables = set()
    for number, chunk in numbered:
        if TABLE_KIND not in chunk.element_kinds:
            continue
        table_key = (chunk.source, chunk.table_id) if chunk.table_id else (chunk.source, chunk.chunk_id)
        if table_key in seen_tables:
            continue
        seen_tables.add(table_key)
        if chunk.table_id:
            related = [item for item in candidates
                       if item.source == chunk.source and item.table_id == chunk.table_id]
        else:
            related = [chunk]
        for item in related or [chunk]:
            tables.append((number, item, display_name(chunk.source, names)))
    return tables


def document_table_chunks(numbered, table_chunks, names):
    """Every table chunk of the numbered sources, not only the retrieved parts, with citation numbers."""
    numbers = {chunk.chunk_id: number for number, chunk in numbered}
    source_numbers = {}
    for number, chunk in numbered:
        source_numbers.setdefault(chunk.source, number)
    tables = []
    for chunk in table_chunks:
        if TABLE_KIND not in chunk.element_kinds:
            continue
        number = numbers.get(chunk.chunk_id, source_numbers.get(chunk.source, 1))
        tables.append((number, chunk, display_name(chunk.source, names)))
    return tables


def render_charts(question, answer, record_id, names, table_chunks, context):
    """The cited tables, or every table of the cited sources when the question asks for a chart."""
    chunks = tuple(table_chunks) if table_chunks else tuple(answer.chunks)
    if asks_for_chart(question):
        numbered = list(enumerate(answer.chunks, 1))
        tables = document_table_chunks(numbered, chunks, names)
    else:
        tables = cited_table_chunks(list(answer.citations), answer, names, chunks)
    render_chart_maker(tables, context.chart_key or record_id, question, context)


def render_not_found(answer, record_id, names):
    st.info(answer.text)
    sources = list(dict.fromkeys(chunk.source for chunk in answer.chunks))[:MAX_SUGGESTIONS]
    if not sources:
        return
    st.markdown(NOT_FOUND_TIP)
    titles = {chunk.source: chunk.title for chunk in answer.chunks}
    for index, source in enumerate(sources):
        name = display_name(source, names)
        # the search knows a file by its title or file name, not by the name made readable
        quoted = name if name == titles[source] else source.rsplit("/", 1)[-1]
        render_question_button(name, main_points_question(quoted), key=f"near-{record_id}-{index}")


def render_answer(question, answer, record_id, names, table_chunks, context: ReplyContext):
    if answer.not_found:
        render_not_found(answer, record_id, names)
    else:
        st.markdown(answer.text)
        load_file = getattr(context.api, "source_file", None) if context.api is not None else None
        file_exists = getattr(context.api, "source_file_exists", None) if context.api is not None else None
        if answer.citations:
            render_sources(answer.citations, record_id, names, load_file, file_exists)
        if not answer.cited:
            if not answer.chunks:
                st.caption(DIRECT_REPLY_NOTE)
            else:
                st.warning(NO_CITATION_WARNING)
    render_charts(question, answer, record_id, names, table_chunks, context)
