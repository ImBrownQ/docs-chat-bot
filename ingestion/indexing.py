"""Index documents: parse, chunk, embed, store chunks and record their status."""
import dataclasses
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from ingestion.chunking import chunk_document, embedding_text
from ingestion.document_kind import guess_kind
from ingestion.documents.parser import parse_document
from ingestion.embedding import embed_in_batches
from ingestion.errors import ServiceError
from ingestion.file_status import NO_TEXT, OK, PARSE_ERROR, WARNING, FileStatus, cached_status, find_status, save_status
from ingestion.fingerprint import content_hash
from ingestion.models import ParseError
from ingestion.settings import PROJECT_ROOT
from ingestion.store import has_source, replace_source

DEFAULT_FOLDER = PROJECT_ROOT / "data"
EXIT_OK = 0
EXIT_SERVICE_DOWN = 1           # Ollama or Qdrant: every later file would fail the same way, so the run stops
EXIT_SOME_FILES_FAILED = 2      # the other files were indexed
FAILURE_MARK = "!!!"
SKIPPED_MARK = "="
SKIPPED = "skipped"
FIX_HINT_LABEL = "Cách sửa:"
NO_TEXT_REASON = "no text extracted; the store keeps what it had for this file"


@dataclass(frozen=True)
class IndexJob:
    """Adapters and options shared by every file in one indexing run."""
    converter: Any
    embedder: Any
    table: Any
    files_table: Any
    key: str
    force: bool = False
    root: Any = PROJECT_ROOT
    kind: str | None = None
    auto_kind: bool = False


@dataclass(frozen=True)
class FileRecord:
    """Status row to write for one file."""
    source: str
    status: str
    reason: str = ""
    warnings: tuple = ()
    chunk_count: int = 0
    fingerprint: tuple = ("", "")
    kind: str = ""
    kind_chosen: bool = False


@dataclass(frozen=True)
class IndexResult:
    source: str
    chunk_count: int
    warnings: tuple
    kind: str = ""


def source_name(path, root=PROJECT_ROOT):
    """One name per file however it was typed: relative to the project, absolute outside it.
    The store replaces rows by this name, so two spellings would otherwise duplicate a file."""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return str(resolved)


def index_file(path, converter, embedder, table, root=PROJECT_ROOT):
    """Parse, chunk, embed, then store. Embedding comes before the store is touched, so a failure
    leaves the file's previous rows in place. A file without text stores nothing and keeps old rows."""
    source = source_name(path, root)
    resolved = str(Path(path).resolve())
    try:
        parsed = parse_document(resolved, converter)
    except ParseError as failure:
        # The parser names the file it was given; show the same name as the other output lines.
        raise ParseError(str(failure).replace(resolved, source)) from failure
    document = dataclasses.replace(parsed, source=source)
    chunks = chunk_document(document)
    if chunks:
        texts = [embedding_text(chunk) for chunk in chunks]
        vectors = embed_in_batches(embedder, texts)
        replace_source(table, chunks, vectors)
    kind = guess_kind(document.title, source)
    return IndexResult(source, len(chunks), tuple(document.warnings), kind)


def status_of(result):
    if not result.chunk_count:
        return NO_TEXT
    if result.warnings:
        return WARNING
    return OK


def hash_or_empty(path):
    """A missing file has no hash; parsing it then fails with a clear ParseError."""
    try:
        return content_hash(path)
    except OSError:
        return ""


def now_text():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def record(job, entry):
    """fingerprint: (content hash, pipeline key), only for an indexed file: failures are never cached."""
    content, key = entry.fingerprint
    in_store = has_source(job.table, entry.source)
    status_row = FileStatus(source=entry.source, status=entry.status, reason=entry.reason,
                            warnings=tuple(entry.warnings), chunk_count=entry.chunk_count, in_store=in_store,
                            content_hash=content, pipeline_key=key, indexed_at=now_text(), kind=entry.kind,
                            kind_chosen=entry.kind_chosen)
    save_status(job.files_table, status_row)


def print_result(result):
    if result.chunk_count:
        print(f"{result.source}: {result.chunk_count} chunk")
    else:
        print(f"{FAILURE_MARK} {result.source}: {NO_TEXT_REASON}")
    for warning in result.warnings:
        print(f"  ⚠ {warning}")


def saved_kind_choice(saved):
    if saved is not None and saved.kind and saved.kind_chosen:
        return saved.kind
    return ""


def resolved_kind(explicit_kind, chosen_kind, guessed_kind):
    if explicit_kind:
        return explicit_kind, True
    if chosen_kind:
        return chosen_kind, True
    return guessed_kind, False


def index_and_record(path, job):
    """Returns (status, chunk count). The status row is written after the chunks: a crash in between
    only makes the next run index the file again, while the other order would hide stale chunks.
    kind: an explicit document kind; None guesses one from the title and file name."""
    source = source_name(path, job.root)
    fingerprint = (hash_or_empty(path), job.key)
    saved = find_status(job.files_table, source)
    chosen_kind = "" if job.auto_kind else saved_kind_choice(saved)
    # chunks are checked too: a --force run may have died after deleting them, or the table was rebuilt
    cached = cached_status(job.files_table, source, *fingerprint)
    unchanged = cached is not None and has_source(job.table, source)
    same_kind = job.kind is None or (cached is not None and cached.kind == job.kind and cached.kind_chosen)
    keep_chosen = job.auto_kind and cached is not None and cached.kind_chosen
    if not job.force and unchanged and same_kind and not keep_chosen:
        print(f"{SKIPPED_MARK} {source}: không đổi, bỏ qua")
        return SKIPPED, 0
    try:
        result = index_file(path, job.converter, job.embedder, job.table, job.root)
    except ParseError as failure:
        print(f"{FAILURE_MARK} {failure}")
        kind, kind_chosen = resolved_kind(job.kind, chosen_kind, guess_kind("", source))
        record(job, FileRecord(source, PARSE_ERROR, reason=str(failure), kind=kind, kind_chosen=kind_chosen))
        return PARSE_ERROR, 0
    print_result(result)
    status = status_of(result)
    kind, kind_chosen = resolved_kind(job.kind, chosen_kind, result.kind)
    if status == NO_TEXT:
        entry = FileRecord(source, status, reason=NO_TEXT_REASON, warnings=result.warnings, kind=kind,
                           kind_chosen=kind_chosen)
    else:
        entry = FileRecord(source, status, warnings=result.warnings, chunk_count=result.chunk_count,
                           fingerprint=fingerprint, kind=kind, kind_chosen=kind_chosen)
    record(job, entry)
    return status, result.chunk_count


def run(paths, job):
    """Returns the exit code."""
    status_counts = Counter()
    chunk_count = 0
    for path in paths:
        try:
            status, stored = index_and_record(path, job)
        except ServiceError as failure:
            print_service_error(failure)
            return EXIT_SERVICE_DOWN
        status_counts[status] += 1
        chunk_count += stored
    failed_count = status_counts[PARSE_ERROR] + status_counts[NO_TEXT]
    print(f"Done: {len(paths)} files, {chunk_count} chunks stored, failed: {failed_count}, "
          f"skipped: {status_counts[SKIPPED]}")
    if failed_count:
        return EXIT_SOME_FILES_FAILED
    return EXIT_OK


def print_service_error(failure):
    print(f"{FAILURE_MARK} {failure}")
    if failure.hint:
        print(f"{FIX_HINT_LABEL} {failure.hint}")
