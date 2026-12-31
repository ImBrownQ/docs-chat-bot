"""Draw a question with its reply: one from storage, or a new one while it is answered."""
import base64
import logging
import re

import streamlit as st

from ui.components.answer import render_answer
from ui.components.document_names import display_names
from ui.components.reply_context import ReplyContext
from ui.components.scroll import ANSWERED, ASKED, scroll_to_question
from ui.config import SERVICE_ERROR
from ui.services.api_client import SAFE_REWRITE_ERROR
from ui.services.api_types import RatingRejectedError
from ui.state.session import (
    RATING_PREFIX,
    AnsweredExchange,
    answered_box,
    begin_waiting,
    end_waiting,
    load_generation,
    replace_history_exchange,
    settle_answered,
    take_question,
    transient_for,
)

SPINNER_TEXT = "Đang đọc tài liệu và soạn câu trả lời…"
RATING_STATE_PREFIX = RATING_PREFIX
RATING_LABELS = {"up": "Hữu ích", "down": "Chưa đúng"}
RATING_ICONS = {"up": ":material/thumb_up:", "down": ":material/thumb_down:"}
NEXT_STEPS_TITLE = "Làm tiếp"
NEXT_SUMMARY = "Chọn tài liệu để tóm tắt"
COPY_BUTTON = "Sao chép"
ID_SAFE = re.compile(r"[^A-Za-z0-9_-]+")

logger = logging.getLogger(__name__)


def copy_html(text, key):
    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    element_id = ID_SAFE.sub("-", f"copy-{key}")
    script = (
        "(function(){var b=document.getElementById('" + element_id + "');if(!b)return;"
        "function done(ok){b.textContent=ok?'Đã sao chép':'Không sao chép được';"
        "setTimeout(function(){b.textContent='" + COPY_BUTTON + "';},1500);}"
        "function fallback(text){try{var area=document.createElement('textarea');area.value=text;"
        "area.style.position='fixed';area.style.opacity='0';document.body.appendChild(area);"
        "area.focus();area.select();var ok=document.execCommand('copy');"
        "document.body.removeChild(area);done(ok);}catch(e){done(false);}}"
        "b.addEventListener('click',function(){var raw=atob(b.dataset.text);"
        "var bytes=Uint8Array.from(raw,function(c){return c.charCodeAt(0);});"
        "var text=new TextDecoder().decode(bytes);"
        "if(navigator.clipboard&&window.isSecureContext){"
        "navigator.clipboard.writeText(text).then(function(){done(true);},function(){fallback(text);});"
        "}else{fallback(text);}});})();"
    )
    return (f'<button id="{element_id}" class="copy-button" type="button" data-text="{payload}">'
            f'{COPY_BUTTON}</button><script>{script}</script>')


def recording_rating(record_id, rating, api):
    api.rate(record_id, rating)
    st.session_state[RATING_STATE_PREFIX + record_id] = rating


def _remember_rating(exchange, rating):
    key = RATING_STATE_PREFIX + exchange.record_id
    if rating is None:
        st.session_state.pop(key, None)
    else:
        st.session_state[key] = rating


def apply_rating(exchange, rating, api, user_id=""):
    if not user_id or not exchange.exchange_id:
        recording_rating(exchange.record_id, rating, api)
        return
    try:
        updated = api.rate(exchange.record_id, rating, user_id=user_id, exchange_id=exchange.exchange_id)
    except RatingRejectedError:
        return
    if updated is None:
        _remember_rating(exchange, rating)
        return
    _remember_rating(exchange, None)
    replace_history_exchange(updated)


def render_rating(exchange, api, user_id=""):
    if exchange.answer is None:
        return
    current = st.session_state.get(RATING_STATE_PREFIX + exchange.record_id)
    if current is None:
        current = exchange.rating
    left, right, copy_column = st.columns(3)
    with left:
        clicked = st.button(RATING_LABELS["up"], key=f"rate-up-{exchange.record_id}",
                            icon=RATING_ICONS["up"], type="primary" if current == "up" else "secondary",
                            width="stretch")
        if clicked:
            apply_rating(exchange, "up", api, user_id)
            st.rerun()
    with right:
        clicked = st.button(RATING_LABELS["down"], key=f"rate-down-{exchange.record_id}",
                            icon=RATING_ICONS["down"], type="primary" if current == "down" else "secondary",
                            width="stretch")
        if clicked:
            apply_rating(exchange, "down", api, user_id)
            st.rerun()
    with copy_column:
        st.html(copy_html(exchange.answer.text, exchange.record_id), unsafe_allow_javascript=True)


def render_next_steps(exchange, open_library):
    if exchange.answer is None or exchange.answer.not_found:
        return
    st.markdown(f"**{NEXT_STEPS_TITLE}**")
    if st.button(NEXT_SUMMARY, key=f"next-summary-{exchange.record_id}", width="stretch"):
        open_library()


def render_question(question):
    with st.chat_message("user"):
        st.markdown(question)


def snapshot_display_names(exchange, titles):
    """Titles captured with the exchange win over the library's, and duplicates are checked across both."""
    merged = dict(titles)
    if exchange.answer is not None:
        for chunk in exchange.answer.chunks:
            if chunk.title:
                merged[chunk.source] = chunk.title
    return display_names(merged)


def render_reply(exchange, titles, api, open_library, user_id="", suggestions_disabled=False):
    if exchange.error:
        st.error(SAFE_REWRITE_ERROR if exchange.error == SAFE_REWRITE_ERROR else SERVICE_ERROR)
    elif exchange.notice:
        st.info(exchange.notice)
    elif exchange.answer is not None:
        generation = load_generation()
        context = ReplyContext(
            api=api,
            user_id=user_id,
            exchange_id=exchange.exchange_id,
            saved_charts=exchange.charts or (),
            chart_key=f"{exchange.record_id}-g{generation}" if user_id else "",
            suggestions_disabled=suggestions_disabled,
        )
        render_answer(exchange.question, exchange.answer, exchange.record_id,
                      snapshot_display_names(exchange, titles), exchange.table_chunks, context)
    render_rating(exchange, api, user_id)
    render_next_steps(exchange, open_library)


def render_exchange(exchange, titles, api, open_library, user_id="", suggestions_disabled=False):
    render_question(exchange.question)
    with st.chat_message("assistant"):
        render_reply(exchange, titles, api, open_library, user_id=user_id,
                     suggestions_disabled=suggestions_disabled)


def render_new_exchange(question, history, titles, api, scroll_slot, open_library, user_id="", conversation_id="",
                        from_queue=False):
    """Asks the question and appends the exchange to session history before any other widget call."""
    number = len(history)
    render_question(question)
    scroll_to_question(scroll_slot, ASKED, number)
    with st.chat_message("assistant"):
        with st.spinner(SPINNER_TEXT):
            box = answered_box()
            generation = load_generation()
            unsaved = transient_for(conversation_id)
            starts_conversation = bool(user_id) and not conversation_id
            waiting = begin_waiting(question if starts_conversation else "")
            try:
                if from_queue:
                    take_question()
                if user_id:
                    exchange = api.ask(question, user_id=user_id, conversation_id=conversation_id,
                                       unsaved=unsaved)
                else:
                    exchange = api.ask(question)
                box.append(AnsweredExchange(exchange, conversation_id, generation))
                history.append(exchange)
            finally:
                end_waiting(waiting)
            settle_answered()
        render_reply(exchange, titles, api, open_library, user_id=user_id)
    scroll_to_question(scroll_slot, ANSWERED, number)
