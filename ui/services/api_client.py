"""The only place the interface calls the backend.

It calls the pipeline in this process, as api/ is still empty. Once there is an HTTP API, only the bodies of these
methods change. No Streamlit calls here."""
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from generation.answer import answer_question
from generation.qa_log import answer_record, append_record, rating_record
from generation.report import ReportDocument, build_report_docx, shorten_highlights
from generation.report import add_penalty_points as add_penalty_highlights
from generation.report import build_report as build_comparison
from generation.summary import summarize_document
from ingestion.document_kind import guess_kind
from ingestion.errors import ServiceError
from ingestion.file_status import files_to_check, load_statuses
from ingestion.fingerprint import current_pipeline_key
from ingestion.models import ParseError
from ingestion.source_files import read_source, source_exists
from ingestion.store import list_source_chunks, list_titles
from ingestion.upload import UploadError, index_uploads, save_upload
from retrieval.retriever import EmptyIndexError
from ui.services.api_types import DocumentRow, Exchange, UploadBusyError

LOG_CHANNEL = "ui"
UNEXPECTED_ERROR = "Có lỗi khi trả lời. Xem terminal."       # for the question log; users read SERVICE_ERROR
EMPTY_DOCUMENT_NOTICE = "Tài liệu này chưa có nội dung để tóm tắt."

logger = logging.getLogger(__name__)


def summary_question(title):
    return f"Tóm tắt tài liệu “{title}”"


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

    def documents(self):
        """Every stored file, or one with a failed status row, sorted by source."""
        titles = list_titles(self.table)
        statuses = {status.source: status for status in load_statuses(self.files_table)}
        rows = []
        for source in sorted(set(titles) | set(statuses)):
            status = statuses.get(source)
            title = titles.get(source, "")
            saved_kind = status.kind if status is not None and status.kind_chosen else ""
            rows.append(DocumentRow(source=source, title=title, kind=saved_kind or guess_kind(title, source),
                                    indexed_at=status.indexed_at if status is not None else "",
                                    status=status.status if status is not None else "",
                                    in_store=source in titles,
                                    content_hash=status.content_hash if status is not None else ""))
        return rows

    def report_versions(self, sources):
        """Fingerprint of each source in the store, so a changed file invalidates an old draft."""
        statuses = {status.source: status for status in load_statuses(self.files_table)}
        versions = []
        for source in sources:
            status = statuses.get(source)
            if status is None:
                versions.append("")
            else:
                versions.append(f"{status.content_hash}:{status.indexed_at}:{status.pipeline_key}")
        return tuple(versions)

    def document_chunks(self, source):
        """Every chunk of a document, in reading order; empty when the store cannot be read."""
        try:
            return list_source_chunks(self.table, source)
        except ServiceError as failure:
            logger.error("Reading chunks of %s failed: %s %s", source, failure, failure.hint)
            return ()

    def source_file(self, source):
        """The original file's bytes, or None when it is not on disk."""
        return read_source(source)

    def source_file_exists(self, source):
        """Whether the original file is on disk, checked without reading its bytes."""
        return source_exists(source)

    def report_document(self, source):
        chunks = tuple(list_source_chunks(self.table, source))
        title = chunks[0].title if chunks else ""
        return ReportDocument(source=source, title=title, chunks=chunks)

    def build_report(self, sources):
        documents = tuple(self.report_document(source) for source in sources)
        return build_comparison(documents, self.chat)

    def shorten_report(self, report):
        return shorten_highlights(report, self.chat)

    def add_penalty_points(self, report):
        documents = report.documents or tuple(self.report_document(row.source) for row in report.rows)
        return add_penalty_highlights(report, documents, self.chat)

    def report_word(self, report, names, chart_images=()):
        return build_report_docx(report, names, chart_images)

    def ask(self, question):
        answer, error, notice = self._answer_or_failure(question)
        record = answer_record(question, LOG_CHANNEL, answer=answer, error=error or notice)
        append_record(record, self.log_path)
        return Exchange(question, record["id"], answer=answer, error=error, notice=notice)

    def summarize(self, source):
        """Summarize one whole document as an exchange, logged like an answer."""
        question = summary_question(source)
        try:
            chunks = tuple(list_source_chunks(self.table, source))
            if not chunks:
                answer, error, notice = None, "", EMPTY_DOCUMENT_NOTICE
            else:
                question = summary_question(chunks[0].title or source)
                answer, error, notice = summarize_document(chunks, self.chat), "", ""
        except ServiceError as failure:
            logger.error("Summarizing %s failed: %s %s", source, failure, failure.hint)
            answer, error, notice = None, str(failure), ""
        except Exception:
            logger.exception("Summarizing %r failed", source)
            answer, error, notice = None, UNEXPECTED_ERROR, ""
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

    def index_files(self, paths, kind=None, auto_kind=False):
        """Yields one result per file as soon as it is indexed. ServiceError stops it: later files would fail too."""
        key = current_pipeline_key(self.ollama)
        yield from index_uploads(paths, self.load_converter(), self.embedder, self.table, self.files_table, key,
                                 kind=kind, auto_kind=auto_kind)
