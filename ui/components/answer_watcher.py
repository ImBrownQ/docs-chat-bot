"""Tự vẽ lại khi câu trả lời tính ở lượt chạy khác về tới, và báo đang chờ."""
import streamlit as st

from ui.state.session import answered_box, upload_dialog_open, waiting_questions

STILL_ANSWERING = "Đang trả lời…"


@st.fragment(run_every=1)
def watch_for_answer():
    if answered_box() and not upload_dialog_open():
        st.rerun()
    if waiting_questions():
        st.caption(STILL_ANSWERING)


def watch_pending_answers():
    if waiting_questions() or answered_box():
        watch_for_answer()
