"""What the chat page shows before the first question: what the assistant does, and questions to try."""
import streamlit as st

from retrieval.retriever import EMPTY_INDEX_MESSAGE
from ui.components.document_names import readable_titles
from ui.components.suggested_question import main_points_question, render_question_button

TITLE = "Bạn cần gì từ tài liệu?"
SUBTITLE = "Hỏi bằng câu bình thường, như hỏi một đồng nghiệp. Mỗi câu nên hỏi trọn ý, không cần từ khoá."
EMPTY_STORE_TIP = "Mở trang Thêm tài liệu ở thanh bên để bắt đầu."
CARDS = [
    (":material/search:", "Tìm thông tin", "Hỏi một điều cụ thể. Câu trả lời kèm nguồn để bạn kiểm tra."),
    (":material/subject:", "Hỏi ý chính", "Đặt tên tài liệu trong ngoặc kép để tìm kỹ trong tài liệu đó."),
    (":material/bar_chart:", "Vẽ biểu đồ", "Khi nguồn có bảng số liệu, mở mục Vẽ biểu đồ dưới câu trả lời."),
]
EXAMPLES_TITLE = "Thử một câu hỏi"
EXAMPLE_COUNT = 3
EXAMPLE_KEY_PREFIX = "example-"


def example_questions(titles):
    """Made from documents in the store, so that a first try has something to find."""
    return [main_points_question(title) for title in readable_titles(titles)[:EXAMPLE_COUNT]]


def render_cards():
    for index, (column, card) in enumerate(zip(st.columns(len(CARDS)), CARDS)):
        icon, name, description = card
        with column.container(border=True, key=f"home-card-{index}", height="stretch"):
            st.markdown(f"**{icon} {name}**")
            st.markdown(description)


def render_examples(titles):
    questions = example_questions(titles)
    if not questions:
        return
    st.markdown(f"**{EXAMPLES_TITLE}**")
    for index, question in enumerate(questions):
        render_question_button(question, question, key=f"{EXAMPLE_KEY_PREFIX}{index}")


def render_start_screen(slot, titles):
    with slot.container():
        st.title(TITLE)
        st.markdown(SUBTITLE)
        render_cards()
        render_examples(titles)


def render_empty_store(slot):
    with slot.container():
        st.title(TITLE)
        st.info(EMPTY_INDEX_MESSAGE)
        st.markdown(EMPTY_STORE_TIP)
