"""Draw a question with its reply: one from the history, or a new one while it is answered."""
import streamlit as st

from ui.components.answer import render_answer
from ui.components.scroll import ANSWERED, ASKED, scroll_to_question
from ui.config import SERVICE_ERROR

SPINNER_TEXT = "Đang đọc tài liệu và soạn câu trả lời…"
RATING_KEY_PREFIX = "rating-"
RATING_STATE_PREFIX = "rating-value-"
RATING_LABELS = {"up": "Hữu ích", "down": "Chưa đúng"}
RATING_ICONS = {"up": ":material/thumb_up:", "down": ":material/thumb_down:"}
NEXT_STEPS_TITLE = "Làm tiếp"
NEXT_SUMMARY = "Chọn tài liệu để tóm tắt"
NEXT_REPORT = "Lập báo cáo so sánh"


def recording_rating(record_id, rating, api):
    api.rate(record_id, rating)
    st.session_state[RATING_STATE_PREFIX + record_id] = rating


def render_rating(exchange, api):
    if exchange.answer is None:
        return
    current = st.session_state.get(RATING_STATE_PREFIX + exchange.record_id)
    left, right = st.columns(2)
    with left:
        clicked = st.button(RATING_LABELS["up"], key=f"rate-up-{exchange.record_id}",
                            icon=RATING_ICONS["up"], type="primary" if current == "up" else "secondary",
                            width="stretch")
        if clicked:
            recording_rating(exchange.record_id, "up", api)
            st.rerun()
    with right:
        clicked = st.button(RATING_LABELS["down"], key=f"rate-down-{exchange.record_id}",
                            icon=RATING_ICONS["down"], type="primary" if current == "down" else "secondary",
                            width="stretch")
        if clicked:
            recording_rating(exchange.record_id, "down", api)
            st.rerun()


def render_next_steps(exchange, open_library):
    if exchange.answer is None or exchange.answer.not_found:
        return
    st.markdown(f"**{NEXT_STEPS_TITLE}**")
    left, right = st.columns(2)
    with left:
        if st.button(NEXT_SUMMARY, key=f"next-summary-{exchange.record_id}", width="stretch"):
            if open_library is not None:
                open_library()
    with right:
        if st.button(NEXT_REPORT, key=f"next-report-{exchange.record_id}", width="stretch"):
            if open_library is not None:
                open_library()


def render_question(question):
    with st.chat_message("user"):
        st.markdown(question)


def render_reply(exchange, names, api, open_library=None):
    if exchange.error:
        st.error(SERVICE_ERROR)
    elif exchange.notice:
        st.info(exchange.notice)
    else:
        load_chunks = api.document_chunks if api is not None else None
        load_file = api.source_file if api is not None else None
        render_answer(exchange.question, exchange.answer, exchange.record_id, names, load_chunks, load_file)
    render_rating(exchange, api)
    render_next_steps(exchange, open_library)


def render_exchange(exchange, names, api, open_library=None):
    render_question(exchange.question)
    with st.chat_message("assistant"):
        render_reply(exchange, names, api, open_library)


def render_new_exchange(question, history, names, api, scroll_slot, open_library=None):
    """Asks the question and adds the exchange to the history."""
    number = len(history)
    render_question(question)
    scroll_to_question(scroll_slot, ASKED, number)
    with st.chat_message("assistant"):
        with st.spinner(SPINNER_TEXT):
            exchange = api.ask(question)
            # before any other st call: a click during the answer (a source, a rating) reruns the script
            # at the next st call, and the answer must already be in the history to be drawn again
            history.append(exchange)
        render_reply(exchange, names, api, open_library)
    scroll_to_question(scroll_slot, ANSWERED, number)
