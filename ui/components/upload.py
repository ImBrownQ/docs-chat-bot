"""Add files from the library: save them under a safe name, then index them like the CLI does."""
import logging
from pathlib import PurePath

import streamlit as st

from ingestion.document_kind import AUTO_KIND, KINDS
from ingestion.documents.parser import SUPPORTED_SUFFIXES
from ingestion.file_status import OK, WARNING
from ingestion.index import SKIPPED
from ui.components.file_warnings import advice_for
from ui.config import MAX_UPLOAD_MB, SERVICE_ERROR
from ui.services.api_client import ServiceError, UploadBusyError
from ui.state.session import mark_upload_dialog_open

TITLE = "Thêm tài liệu"
UPLOADER_LABEL = "Chọn file PDF, DOCX, PPTX hoặc XLSX"
KIND_LABEL = "Loại tài liệu"
KEEP_KIND = "Giữ loại hiện tại"
KIND_OPTIONS = (KEEP_KIND, AUTO_KIND, *KINDS)
KIND_KEY = "upload-kind"
INDEX_BUTTON = "Thêm vào thư viện"
INDEX_BUTTON_KEY = "index-uploads"
UPLOAD_TYPES = [suffix.lstrip(".") for suffix in SUPPORTED_SUFFIXES]
RUNNING_LABEL = "Đang đọc tài liệu… Bản quét có thể mất vài phút."
DONE_LABEL = "Đã đọc xong"
FAILED_LABEL = "Chưa đọc hết tài liệu"
BUSY_MESSAGE = "Đang có người khác thêm tài liệu. Bạn đợi một lát rồi bấm lại."

logger = logging.getLogger(__name__)


def kind_choice(option):
    if option == KEEP_KIND:
        return None, False
    if option == AUTO_KIND:
        return None, True
    return option, False


def render_result(result):
    name = f"`{PurePath(result.source).name}`"           # code style: an underscore in a name is not italics
    if result.detail:
        logger.warning("%s: %s. %s", result.source, result.status, result.detail)
    if result.status == OK:
        st.success(f"{name}: sẵn sàng để hỏi.")
    elif result.status == WARNING:
        st.warning(f"{name}: đã thêm, nhưng {advice_for(result.status)}.")
    elif result.status == SKIPPED:
        st.info(f"{name}: đã có trong thư viện, không có gì thay đổi.")
    else:
        st.error(f"{name}: {advice_for(result.status)}.")


def index_with_progress(paths, api, kind=None, auto_kind=False):
    """Returns the results of the files indexed, also those done before a service failed (shown here)."""
    results = []
    with st.status(RUNNING_LABEL) as progress:
        try:
            for result in api.index_files(paths, kind, auto_kind):
                results.append(result)
        except ServiceError as failure:
            progress.update(label=FAILED_LABEL, state="error")
            logger.error("Indexing uploads stopped: %s %s", failure, failure.hint)
            st.error(SERVICE_ERROR)
            return results
        progress.update(label=DONE_LABEL, state="complete")
    return results


def add_files(uploaded_files, api, kind=None, auto_kind=False):
    with api.exclusive_upload():
        paths, refusals = api.save_files(uploaded_files)
        for refusal in refusals:
            st.error(refusal)
        results = index_with_progress(paths, api, kind, auto_kind) if paths else []
    for result in results:
        render_result(result)


def close_upload_dialog():
    mark_upload_dialog_open(False)


@st.dialog(TITLE, width="large", on_dismiss=close_upload_dialog)
def open_upload_dialog(api):
    mark_upload_dialog_open(True)
    try:
        api.prepare_uploads()
    except ServiceError as failure:
        logger.error("Preparing uploads failed: %s", failure)
        st.error(SERVICE_ERROR)
        return
    uploaded_files = st.file_uploader(UPLOADER_LABEL, type=UPLOAD_TYPES, accept_multiple_files=True,
                                      max_upload_size=MAX_UPLOAD_MB)
    kind_option = st.selectbox(KIND_LABEL, KIND_OPTIONS, key=KIND_KEY)
    clicked = st.button(INDEX_BUTTON, key=INDEX_BUTTON_KEY, type="primary", disabled=not uploaded_files)
    if not clicked:
        return
    try:
        kind, auto_kind = kind_choice(kind_option)
        add_files(uploaded_files, api, kind, auto_kind)
    except UploadBusyError:
        st.warning(BUSY_MESSAGE)
