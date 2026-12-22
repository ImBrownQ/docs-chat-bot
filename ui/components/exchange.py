"""Draw a question with its reply: one from the history, or a new one while it is answered."""
import streamlit as st

from ui.components.answer import render_answer
from ui.components.scroll import ANSWERED, ASKED, scroll_to_question
from ui.config import SERVICE_ERROR

SPINNER_TEXT = "Đang đọc tài liệu và soạn câu trả lời…"
RATING_KEY_PREFIX = "rating-"
RATING_NAMES = {0: "down", 1: "up", None: None}     # st.feedback("thumbs") value → log value


def save_rating(record_id, api):
    value = st.session_state[RATING_KEY_PREFIX + record_id]
    api.rate(record_id, RATING_NAMES[value])


def render_rating(exchange, api):
    if exchange.answer is None:
        return
    st.feedback("thumbs", key=RATING_KEY_PREFIX + exchange.record_id,
                on_change=save_rating, args=(exchange.record_id, api))


def render_question(question):
    with st.chat_message("user"):
        st.markdown(question)


def render_reply(exchange, names, api):
    if exchange.error:
        st.error(SERVICE_ERROR)
    elif exchange.notice:
        st.info(exchange.notice)
    else:
        render_answer(exchange.question, exchange.answer, exchange.record_id, names)
    render_rating(exchange, api)


def render_exchange(exchange, names, api):
    render_question(exchange.question)
    with st.chat_message("assistant"):
        render_reply(exchange, names, api)


def render_new_exchange(question, history, names, api, scroll_slot):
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
        render_reply(exchange, names, api)
    scroll_to_question(scroll_slot, ANSWERED, number)
