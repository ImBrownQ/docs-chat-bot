"""Upload page (U7): save the chosen files under data/uploads/, then index them as the CLI does.

Takes the store, the Ollama client, the embedder, the converter and a lock as parameters, so tests run it
with fakes (AppTest). The lock lets one upload index at a time across sessions: two would write the store
at once. Answering may run meanwhile: measured on 32 GB, indexing scans took 2.1 GB and answers kept their speed."""
import streamlit as st

from ingestion.documents.parser import SUPPORTED_SUFFIXES
from ingestion.fingerprint import current_pipeline_key
from ingestion.file_status import NO_TEXT, OK, PARSE_ERROR, WARNING
from ingestion.index import SKIPPED
from ingestion.errors import ServiceError
from ingestion.upload import UploadError, index_uploads, save_upload

TITLE = "Tải tài liệu lên"
UPLOADER_LABEL = "Chọn file PDF, DOCX, PPTX hoặc XLSX"
INDEX_BUTTON = "Nạp vào kho"
INDEX_BUTTON_KEY = "index-uploads"
UPLOAD_TYPES = [suffix.lstrip(".") for suffix in SUPPORTED_SUFFIXES]
MAX_UPLOAD_MB = 50
RUNNING_LABEL = "Đang đọc và nạp tài liệu…"
DONE_LABEL = "Đã nạp xong"
FAILED_LABEL = "Nạp bị dừng"
BUSY_MESSAGE = "Đang có người khác nạp tài liệu. Đợi xong rồi bấm lại."
FAILURE_LABELS = {PARSE_ERROR: "không đọc được file", NO_TEXT: "không đọc được chữ, kho giữ bản cũ nếu có"}


def save_all(uploaded_files, folder):
    """Returns (saved paths, messages for the refused files)."""
    paths = []
    refusals = []
    for uploaded in uploaded_files:
        try:
            paths.append(save_upload(uploaded.name, uploaded.getvalue(), folder))
        except UploadError as refusal:
            refusals.append(str(refusal))
    return paths, refusals


def render_result(result):
    source = f"`{result.source}`"           # code style: an underscore in a name is not italics
    if result.status == OK:
        st.success(f"{source}: {result.chunk_count} đoạn")
    elif result.status == WARNING:
        st.warning(f"{source}: {result.chunk_count} đoạn, có cảnh báo: {result.detail}")
    elif result.status == SKIPPED:
        st.info(f"{source}: không đổi, bỏ qua")
    else:
        label = FAILURE_LABELS.get(result.status, result.status)
        st.error(f"{source}: {label}. {result.detail}")


def index_with_progress(paths, table, files_table, client, embedder, converter):
    """Returns the results of the files indexed, also those done before an Ollama error (shown here)."""
    results = []
    with st.status(RUNNING_LABEL) as progress:
        try:
            key = current_pipeline_key(client)
            for result in index_uploads(paths, converter, embedder, table, files_table, key):
                results.append(result)
        except ServiceError as failure:
            progress.update(label=FAILED_LABEL, state="error")
            st.error(str(failure))          # the hint holds a command: CLIs only
            return results
        progress.update(label=DONE_LABEL, state="complete")
    return results


def render_upload_page(table, files_table, client, embedder, converter, lock, folder):
    st.title(TITLE)
    uploaded_files = st.file_uploader(UPLOADER_LABEL, type=UPLOAD_TYPES, accept_multiple_files=True,
                                      max_upload_size=MAX_UPLOAD_MB)
    clicked = st.button(INDEX_BUTTON, key=INDEX_BUTTON_KEY, disabled=not uploaded_files)
    if not clicked:
        return
    if not lock.acquire(blocking=False):
        st.warning(BUSY_MESSAGE)
        return
    try:
        paths, refusals = save_all(uploaded_files, folder)
        for refusal in refusals:
            st.error(refusal)
        results = []
        if paths:
            results = index_with_progress(paths, table, files_table, client, embedder, converter)
    finally:
        lock.release()
    for result in results:
        render_result(result)
