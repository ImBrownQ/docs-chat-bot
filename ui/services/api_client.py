"""The only place the interface calls the backend.

It calls the pipeline in this process, as api/ is still empty. Once there is an HTTP API, only the bodies of these
methods change. No Streamlit calls here."""
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from generation.answer import Answer, answer_question
from generation.qa_log import answer_record, append_record, rating_record
from ingestion.errors import ServiceError
from ingestion.file_status import files_to_check
from ingestion.fingerprint import current_pipeline_key
from ingestion.models import ParseError
from ingestion.store import list_titles
from ingestion.upload import UploadError, index_uploads, save_upload
from retrieval.retriever import EmptyIndexError

LOG_CHANNEL = "ui"
UNEXPECTED_ERROR = "Có lỗi khi trả lời. Xem terminal."       # for the question log; users read SERVICE_ERROR

logger = logging.getLogger(__name__)


class UploadBusyError(Exception):
    """Another upload is being indexed."""


@dataclass(frozen=True)
class Exchange:
    """One question and its outcome: an answer, an error, or a notice (empty store).

    record_id: the id of its line in the question log, so a rating can point to it.
    error: the technical reason, for the log; users read SERVICE_ERROR instead."""
    question: str
    record_id: str
    answer: Answer | None = None
    error: str = ""
    notice: str = ""


@dataclass(frozen=True, kw_only=True)
class ApiClient:
    """load_converter: a function, as the converter is slow to build and only uploads need it.
    upload_lock: one upload indexes at a time across sessions, as two would write the store at once. Answering may run
    meanwhile: measured on 32 GB, indexing scans took 2.1 GB and answers kept their speed."""
    table: Any
    files_table: Any
    retriever: Any = None
    chat: Any = None
    log_path: Any = None
    ollama: Any = None
    embedder: Any = None
    load_converter: Any = None
    upload_lock: Any = None
    upload_folder: Any = None

    def document_titles(self):
        """{source: title}"""
        return list_titles(self.table)

    def documents_to_check(self):
        return files_to_check(self.files_table)

    def ask(self, question):
        answer, error, notice = self._answer_or_failure(question)
        record = answer_record(question, LOG_CHANNEL, answer=answer, error=error or notice)
        append_record(record, self.log_path)
        return Exchange(question, record["id"], answer=answer, error=error, notice=notice)

    def _answer_or_failure(self, question):
        """Returns (answer, error, notice): one of them is set."""
        try:
            return answer_question(question, self.retriever, self.chat), "", ""
        except EmptyIndexError as empty:
            return None, "", str(empty)          # store emptied after the page opened
        except ServiceError as failure:
            logger.error("Answering failed: %s %s", failure, failure.hint)
            return None, str(failure), ""
        except Exception:
            logger.exception("Answering %r failed", question)
            return None, UNEXPECTED_ERROR, ""

    def rate(self, record_id, rating):
        append_record(rating_record(record_id, rating), self.log_path)

    def prepare_uploads(self):
        """Raises ServiceError when files cannot be read here: Tesseract or its Vietnamese data is missing."""
        try:
            self.load_converter()
        except ParseError as failure:
            raise ServiceError(str(failure)) from failure

    @contextmanager
    def exclusive_upload(self):
        if not self.upload_lock.acquire(blocking=False):
            raise UploadBusyError
        try:
            yield
        finally:
            self.upload_lock.release()

    def save_files(self, uploaded_files):
        """Returns (saved paths, messages for the refused files)."""
        paths = []
        refusals = []
        for uploaded in uploaded_files:
            try:
                paths.append(save_upload(uploaded.name, uploaded.getvalue(), self.upload_folder))
            except UploadError as refusal:
                refusals.append(str(refusal))
        return paths, refusals

    def index_files(self, paths):
        """Yields one result per file as soon as it is indexed. ServiceError stops it: later files would fail too."""
        key = current_pipeline_key(self.ollama)
        yield from index_uploads(paths, self.load_converter(), self.embedder, self.table, self.files_table, key)
