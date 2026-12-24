"""Data types of the UI service layer: library rows, exchanges and upload errors."""
from dataclasses import dataclass

from generation.answer import Answer


class UploadBusyError(Exception):
    """Another upload is being indexed."""


@dataclass(frozen=True)
class DocumentRow:
    """One file in the library: its name, kind, when it was indexed and its last status."""
    source: str
    title: str
    kind: str
    indexed_at: str
    status: str
    in_store: bool
    content_hash: str = ""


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
