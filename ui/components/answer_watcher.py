"""Tự vẽ lại khi câu trả lời tính ở lượt chạy khác về tới, và báo đang chờ."""
import streamlit as st

from ui.state.session import answered_box, upload_dialog_open, waiting_questions

STILL_ANSWERING = "Đang trả lời…"


@st.fragment(run_every=1)
def watch_for_answer():
    waiting = waiting_questions()
    if not upload_dialog_open() and (answered_box() or not waiting):
        st.rerun()
    if waiting:
        st.caption(STILL_ANSWERING)


def watch_pending_answers():
    if waiting_questions() or answered_box():
        watch_for_answer()
