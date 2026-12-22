"""Draw one answer: its text, sources, charts from the source tables, and a way on when nothing was found."""
import streamlit as st

from ui.components.charts.maker import render_chart_maker
from ui.components.document_names import display_name
from ui.components.sources import friendly_label, render_sources
from ui.components.suggested_question import main_points_question, render_question_button

NO_CITATION_WARNING = "Câu trả lời này chưa có nguồn. Hãy kiểm tra lại với tài liệu gốc trước khi dùng."
NOT_FOUND_TIP = "Bạn thử nêu rõ tên tài liệu, mã căn hoặc tên dự án, hoặc hỏi về một trong các tài liệu gần nhất:"
MAX_SUGGESTIONS = 3
CHART_WORDS = ("biểu đồ", "đồ thị", "chart")


def asks_for_chart(question):
    folded = question.casefold()
    return any(word in folded for word in CHART_WORDS)


def render_charts(question, answer, record_id, names):
    """The cited tables; every table found when the question asks for a chart, as the model may not cite one."""
    wanted = asks_for_chart(question)
    numbered = answer.citations
    if wanted:
        numbered = enumerate(answer.chunks, 1)       # the numbers the model saw
    tables = [(number, chunk, friendly_label(chunk, names)) for number, chunk in numbered]
    render_chart_maker(tables, record_id, question, opened=wanted)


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


def render_answer(question, answer, record_id, names):
    if answer.not_found:
        render_not_found(answer, record_id, names)
    else:
        st.markdown(answer.text)
        if answer.citations:
            render_sources(answer.citations, record_id, names)
        if not answer.cited:
            st.warning(NO_CITATION_WARNING)
    render_charts(question, answer, record_id, names)
