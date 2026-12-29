"""The document library: search, filter, pick files, then summarize one or compare several."""
import logging
from datetime import datetime

import streamlit as st

from ingestion.document_kind import KINDS
from ingestion.file_status import NO_TEXT, OK, PARSE_ERROR, WARNING
from ui.components.account import demo_users_of, ensure_active_user
from ui.components.answer_watcher import watch_pending_answers
from ui.components.document_names import display_name, display_names
from ui.components.file_warnings import render_file_warnings
from ui.components.upload import open_upload_dialog
from ui.config import SERVICE_ERROR
from ui.services.api_client import ServiceError
from ui.state.selection import selected_sources, toggle_source
from ui.state.session import (
    AnsweredExchange,
    answered_box,
    begin_waiting,
    current_history,
    end_waiting,
    load_generation,
    reset_upload_dialog_open,
    selected_conversation_id,
    settle_answered,
)

TITLE = "Tài liệu"
SUBTITLE = "Chọn một file để tóm tắt, hoặc nhiều file để lập báo cáo."
ADD_BUTTON = "Thêm tài liệu"
ADD_BUTTON_KEY = "add-documents"
SEARCH_LABEL = "Tìm theo tên"
SEARCH_PLACEHOLDER = "Tìm theo tên tài liệu"
SEARCH_KEY = "library-search"
KIND_LABEL = "Loại tài liệu"
KIND_KEY = "library-kind"
ALL_KINDS = "Tất cả loại"
TABLE_KEY = "library-table"
SELECTION_BAR_KEY = "library-selection"
SUMMARY_KEY = "library-summarize"
REPORT_KEY = "library-report"
PICK_KEY_PREFIX = "pick-"
SUMMARY_NONE = "Chưa chọn tài liệu nào"
SUMMARY_SPINNER = "Đang tóm tắt tài liệu…"
SUMMARY_BUTTON = "Tóm tắt tài liệu này"
REPORT_BUTTON = "Lập báo cáo so sánh"
NO_DOCUMENTS = "Chưa có tài liệu nào. Bấm Thêm tài liệu để bắt đầu."
NO_MATCH = "Không tìm thấy tài liệu phù hợp."
COLUMN_TITLES = ("Chọn", "Tên tài liệu", "Loại", "Ngày thêm", "Tình trạng")
COLUMN_WIDTHS = (1, 4, 1.5, 1.5, 2.5)
STATUS_LABELS = {
    OK: "Sẵn sàng",
    WARNING: "Khó đọc, nên kiểm tra lại",
    PARSE_ERROR: "Không mở được",
    NO_TEXT: "Không có chữ",
}
DEFAULT_STATUS = "Sẵn sàng"
DATE_FORMAT = "%d/%m/%Y"

logger = logging.getLogger(__name__)


def format_added(indexed_at):
    if not indexed_at:
        return ""
    try:
        moment = datetime.fromisoformat(indexed_at)
    except ValueError:
        return indexed_at
    return moment.strftime(DATE_FORMAT)


def status_text(status):
    return STATUS_LABELS.get(status, DEFAULT_STATUS)


def name_key(entry):
    return entry[0].casefold()


def table_rows(api):
    """Rows with readable names, sorted by name, or None when Qdrant is down."""
    try:
        rows = api.documents()
    except ServiceError as failure:
        logger.error("Opening the library failed: %s %s", failure, failure.hint)
        st.error(SERVICE_ERROR)
        return None
    titles = {row.source: row.title for row in rows if row.title}
    names = display_names(titles)
    entries = [(display_name(row.source, names), row) for row in rows]
    entries.sort(key=name_key)
    return entries


def render_files_to_check(api, entries):
    names = {row.source: name for name, row in entries}
    try:
        statuses = api.documents_to_check()
    except ServiceError as failure:
        logger.error("Reading files to check failed: %s %s", failure, failure.hint)
        return
    render_file_warnings(statuses, names)


def matches(name, row, query, kind):
    folded = query.strip().casefold()
    if folded and folded not in name.casefold() and folded not in row.source.casefold():
        return False
    return kind == ALL_KINDS or row.kind == kind


def render_header(api):
    heading, action = st.columns([4, 1], vertical_alignment="bottom")
    with heading:
        st.title(TITLE)
        st.markdown(SUBTITLE)
    with action:
        if st.button(ADD_BUTTON, key=ADD_BUTTON_KEY, icon=":material/add:", type="primary", width="stretch"):
            open_upload_dialog(api)


def render_filters():
    search, kind = st.columns([3, 1.2])
    with search:
        query = st.text_input(SEARCH_LABEL, placeholder=SEARCH_PLACEHOLDER, key=SEARCH_KEY,
                              label_visibility="collapsed")
    with kind:
        selected_kind = st.selectbox(KIND_LABEL, (ALL_KINDS, *KINDS), key=KIND_KEY, label_visibility="collapsed")
    return query, selected_kind


def render_header_row():
    columns = st.columns(COLUMN_WIDTHS)
    for column, title in zip(columns, COLUMN_TITLES, strict=True):
        column.markdown(f"**{title}**")


def render_row(name, row, selected):
    columns = st.columns(COLUMN_WIDTHS)
    with columns[0]:
        checked = st.checkbox(f"Chọn {name}", value=row.source in selected, key=f"{PICK_KEY_PREFIX}{row.source}",
                              disabled=not row.in_store, label_visibility="collapsed")
        if checked != (row.source in selected):
            toggle_source(row.source, checked)
    columns[1].markdown(f"**{name}**")
    columns[2].markdown(row.kind)
    columns[3].markdown(format_added(row.indexed_at))
    columns[4].markdown(status_text(row.status))


def selection_summary(count):
    if count == 0:
        return SUMMARY_NONE
    if count == 1:
        return "Đã chọn 1 tài liệu"
    return f"Đã chọn {count} tài liệu"


def retain_known(known_sources):
    selected = selected_sources()
    selected[:] = [source for source in selected if source in known_sources]


def summarize_into_history(api, source, open_chat):
    users = demo_users_of(api)
    if not users:
        history = current_history()
        with st.spinner(SUMMARY_SPINNER):
            exchange = api.summarize(source)
        history.append(exchange)
        open_chat()
        return
    user_id = ensure_active_user(users)
    conversation_id = selected_conversation_id()
    with st.spinner(SUMMARY_SPINNER):
        box = answered_box()
        generation = load_generation()
        waiting = begin_waiting()
        try:
            exchange = api.summarize(source, user_id=user_id, conversation_id=conversation_id)
            box.append(AnsweredExchange(exchange, conversation_id, generation, from_library=True))
        finally:
            end_waiting(waiting)
        settle_answered()
    open_chat()


def render_selection_bar(selected, api, open_chat, on_report):
    with st.container(border=True, key=SELECTION_BAR_KEY):
        summary, summarize_column, report_column = st.columns([3, 1.5, 1.5], vertical_alignment="center")
        summary.markdown(f"**{selection_summary(len(selected))}**")
        summarize = summarize_column.button(SUMMARY_BUTTON, key=SUMMARY_KEY, disabled=len(selected) != 1,
                                            width="stretch")
        report = report_column.button(REPORT_BUTTON, key=REPORT_KEY, disabled=len(selected) < 2, type="primary",
                                      width="stretch")
    if summarize:
        summarize_into_history(api, selected[0], open_chat)
    if report:
        on_report()


def render_table(entries, query, kind):
    shown = [(name, row) for name, row in entries if matches(name, row, query, kind)]
    if not shown:
        st.info(NO_MATCH if entries else NO_DOCUMENTS)
        return
    with st.container(border=True, key=TABLE_KEY):
        render_header_row()
        selected = selected_sources()
        for name, row in shown:
            render_row(name, row, selected)


def render_library(api, open_chat, on_report):
    reset_upload_dialog_open()
    current_generation = load_generation()
    pending = list(answered_box())
    settle_answered()
    library_done = any(
        item.from_library and item.generation == current_generation
        for item in pending
    )
    if library_done:
        open_chat()
    render_header(api)
    entries = table_rows(api)
    if entries is None:
        watch_pending_answers()
        return
    retain_known({row.source for _name, row in entries})
    if not entries:
        st.info(NO_DOCUMENTS)
        render_selection_bar(selected_sources(), api, open_chat, on_report)
        watch_pending_answers()
        return
    render_files_to_check(api, entries)
    query, kind = render_filters()
    render_table(entries, query, kind)
    render_selection_bar(selected_sources(), api, open_chat, on_report)
    watch_pending_answers()
