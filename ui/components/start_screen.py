"""What the chat page shows before the first question: the question box, what the assistant does, examples."""
import streamlit as st

from retrieval.retriever import EMPTY_INDEX_MESSAGE
from ui.components.document_names import readable_titles
from ui.components.suggested_question import main_points_question, render_question_button
from ui.state.session import queue_question

TITLE = "Bạn cần gì từ tài liệu?"
SUBTITLE = "Hỏi bằng câu bình thường, như hỏi một đồng nghiệp."
EMPTY_STORE_TIP = "Mở trang Thêm tài liệu ở thanh bên để bắt đầu."
HERO_FORM_KEY = "hero-question-form"
HERO_INPUT_KEY = "hero-question-input"
HERO_PLACEHOLDER = "Ví dụ: Chính sách làm việc linh hoạt có hiệu lực từ ngày nào?"
HERO_BUTTON = "Gửi câu hỏi"
CARDS = [
    ("Tìm thông tin", "Hỏi một điều cụ thể. Câu trả lời kèm trang gốc để kiểm tra.", "Xem câu trả lời mẫu"),
    ("Tóm tắt", "Chọn một tài liệu, nhận ý chính, mốc ngày và số tiền.", "Chọn tài liệu"),
    ("Lập báo cáo", "Chọn nhiều tài liệu, nhận bảng so sánh và file Word.", "Chọn các tài liệu"),
]
SUMMARY_CARD = 1
REPORT_CARD = 2
EXAMPLES_TITLE = "Thử một câu hỏi"
EXAMPLE_COUNT = 3
EXAMPLE_KEY_PREFIX = "example-"


def example_questions(titles):
    """Made from documents in the store, so that a first try has something to find."""
    return [main_points_question(title) for title in readable_titles(titles)[:EXAMPLE_COUNT]]


def ask_from_hero():
    question = st.session_state.get(HERO_INPUT_KEY, "").strip()
    if not question:
        return
    queue_question(question)
    st.rerun()


def render_hero():
    with st.form(HERO_FORM_KEY, border=True):
        question_column, button_column = st.columns([5, 1])
        question_column.text_input("Câu hỏi", placeholder=HERO_PLACEHOLDER, key=HERO_INPUT_KEY,
                                   label_visibility="collapsed")
        if button_column.form_submit_button(HERO_BUTTON, type="primary", width="stretch"):
            ask_from_hero()


def render_card(index, card, examples, open_library):
    title, description, action = card
    with st.container(border=True, key=f"home-card-{index}"):
        st.markdown(f"**{title}**")
        st.markdown(description)
        if index == 0:
            question = examples[0] if examples else ""
            st.button(action, key=f"home-action-{index}", disabled=not question,
                      on_click=queue_question, args=(question,), width="stretch")
            return
        if st.button(action, key=f"home-action-{index}", width="stretch"):
            if open_library is not None:
                open_library()


def render_cards(examples, open_library):
    columns = st.columns(len(CARDS))
    for index, (column, card) in enumerate(zip(columns, CARDS, strict=True)):
        with column:
            render_card(index, card, examples, open_library)


def render_examples(titles):
    questions = example_questions(titles)
    if not questions:
        return
    st.markdown(f"**{EXAMPLES_TITLE}**")
    for index, question in enumerate(questions):
        render_question_button(question, question, key=f"{EXAMPLE_KEY_PREFIX}{index}")


def render_start_screen(slot, titles, open_library=None):
    examples = example_questions(titles)
    with slot.container():
        st.title(TITLE)
        st.markdown(SUBTITLE)
        render_hero()
        render_cards(examples, open_library)
        render_examples(titles)


def render_empty_store(slot):
    with slot.container():
        st.title(TITLE)
        st.info(EMPTY_INDEX_MESSAGE)
        st.markdown(EMPTY_STORE_TIP)
