"""Sidebar warning for files whose last indexing failed or had warnings (U11), read from the files table."""
import streamlit as st

from ingestion.file_status import NO_TEXT, PARSE_ERROR, WARNING, files_to_check

STATUS_LABELS = {PARSE_ERROR: "Không đọc được file", NO_TEXT: "Không đọc được chữ", WARNING: "Có cảnh báo"}
INDEXED_LABEL = "đã nạp"
OLD_VERSION_LABEL = "đang dùng bản cũ"
NOT_IN_STORE_LABEL = "chưa có trong kho"
WARNING_SEPARATOR = "; "


def store_label(status):
    if status.status == WARNING:
        return INDEXED_LABEL
    if status.in_store:
        return OLD_VERSION_LABEL
    return NOT_IN_STORE_LABEL


def describe(status):
    detail = status.reason or WARNING_SEPARATOR.join(status.warnings)
    label = STATUS_LABELS.get(status.status, status.status)
    return f"**{status.source}**: {label}. {detail} ({store_label(status)})"


def render_file_warnings(files_table):
    statuses = files_to_check(files_table)
    if not statuses:
        return
    st.warning(f"{len(statuses)} file cần kiểm tra")
    lines = [f"- {describe(status)}" for status in statuses]
    with st.expander("File cần kiểm tra"):
        st.markdown("\n".join(lines))
