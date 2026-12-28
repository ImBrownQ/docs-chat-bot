"""Library page warning for files whose last indexing failed or had warnings (U11).

Users read what to do about a file; the parser's own message stays in the files table and the CLI output."""
import streamlit as st

from ingestion.file_status import NO_TEXT, PARSE_ERROR, WARNING
from ui.components.document_names import display_name

ADVICE = {
    PARSE_ERROR: "không mở được. File có thể bị hỏng hoặc có mật khẩu, hãy lưu lại rồi thêm lại",
    NO_TEXT: "không đọc được chữ. Hãy quét lại rõ hơn rồi thêm lại",
    WARNING: "có phần khó đọc. Hãy đối chiếu với file gốc khi dùng số liệu",
}
UNKNOWN_ADVICE = "cần kiểm tra lại"
WARNINGS_KEY = "file-warnings"
OLD_VERSION_NOTE = " Trợ lý đang dùng bản cũ."


def advice_for(status):
    return ADVICE.get(status, UNKNOWN_ADVICE)


def describe(status, names):
    line = f"**{display_name(status.source, names)}**: {advice_for(status.status)}."
    if status.status != WARNING and status.in_store:
        line += OLD_VERSION_NOTE
    return line


def render_file_warnings(statuses, names):
    if not statuses:
        return
    lines = [f"- {describe(status, names)}" for status in statuses]
    # The icon is part of the label (style.css puts it at the end of the row): with icon=, Streamlit swaps it
    # for the arrow on hover, which flickers.
    with st.expander(f"{len(statuses)} tài liệu cần kiểm tra :material/warning:", key=WARNINGS_KEY, expanded=True):
        st.markdown("\n".join(lines))
