"""Index documents: python -m ingestion.index [--force] [file|folder ...] (default: the project's data folder).
Each file is parsed, chunked, embedded and stored; a file that fails is reported and the others go on.
A file whose content and pipeline are unchanged since its last successful indexing is skipped."""
import argparse
import dataclasses
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ingestion.chunking import chunk_document, embedding_text
from ingestion.documents.converter import build_converter
from ingestion.document_kind import KINDS, guess_kind
from ingestion.documents.parser import SUPPORTED_SUFFIXES, parse_document
from ingestion.embedding import build_embedder, build_sparse_embedder, embed_in_batches
from ingestion.file_status import (NO_TEXT, OK, PARSE_ERROR, WARNING, FileStatus, cached_status,
                                   open_files, save_status)
from ingestion.fingerprint import content_hash, current_pipeline_key
from ingestion.models import ParseError
from ingestion.errors import ServiceError
from ingestion.ollama import ollama_client
from ingestion.qdrant import build_client
from ingestion.settings import PROJECT_ROOT
from ingestion.store import has_source, open_chunks, replace_source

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
class IndexResult:
    source: str
    chunk_count: int
    warnings: tuple
    kind: str = ""


def find_documents(paths):
    """A file is kept as given (a wrong one fails later with a clear error); a folder is searched recursively."""
    found = []
    for path in paths:
        if not Path(path).is_dir():
            found.append(path)
            continue
        for candidate in sorted(Path(path).rglob("*")):
            if candidate.is_file() and candidate.suffix.lower() in SUPPORTED_SUFFIXES:
                found.append(str(candidate))
    return found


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


def record(files_table, table, source, status, reason="", warnings=(), chunk_count=0, fingerprint=("", ""), kind=""):
    """fingerprint: (content hash, pipeline key), only for an indexed file: failures are never cached."""
    content, key = fingerprint
    in_store = has_source(table, source)
    status_row = FileStatus(source=source, status=status, reason=reason, warnings=tuple(warnings),
                            chunk_count=chunk_count, in_store=in_store, content_hash=content,
                            pipeline_key=key, indexed_at=now_text(), kind=kind)
    save_status(files_table, status_row)


def print_result(result):
    if result.chunk_count:
        print(f"{result.source}: {result.chunk_count} chunk")
    else:
        print(f"{FAILURE_MARK} {result.source}: {NO_TEXT_REASON}")
    for warning in result.warnings:
        print(f"  ⚠ {warning}")


def index_and_record(path, converter, embedder, table, files_table, key, force, root, kind=None):
    """Returns (status, chunk count). The status row is written after the chunks: a crash in between
    only makes the next run index the file again, while the other order would hide stale chunks.
    kind: an explicit document kind; None guesses one from the title and file name."""
    source = source_name(path, root)
    fingerprint = (hash_or_empty(path), key)
    # chunks are checked too: a --force run may have died after deleting them, or the table was rebuilt
    cached = cached_status(files_table, source, *fingerprint)
    unchanged = cached is not None and has_source(table, source)
    same_kind = kind is None or cached is None or cached.kind == kind
    if not force and unchanged and same_kind:
        print(f"{SKIPPED_MARK} {source}: không đổi, bỏ qua")
        return SKIPPED, 0
    try:
        result = index_file(path, converter, embedder, table, root)
    except ParseError as failure:
        print(f"{FAILURE_MARK} {failure}")
        record(files_table, table, source, PARSE_ERROR, reason=str(failure),
               kind=kind or guess_kind("", source))
        return PARSE_ERROR, 0
    print_result(result)
    status = status_of(result)
    saved_kind = kind or result.kind
    if status == NO_TEXT:
        record(files_table, table, source, status, reason=NO_TEXT_REASON, warnings=result.warnings, kind=saved_kind)
    else:
        record(files_table, table, source, status, warnings=result.warnings, chunk_count=result.chunk_count,
               fingerprint=fingerprint, kind=saved_kind)
    return status, result.chunk_count


def run(paths, converter, embedder, table, files_table, key, force=False, root=PROJECT_ROOT, kind=None):
    """Returns the exit code."""
    status_counts = Counter()
    chunk_count = 0
    for path in paths:
        try:
            status, stored = index_and_record(path, converter, embedder, table, files_table, key, force, root,
                                              kind)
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


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="python -m ingestion.index")
    parser.add_argument("paths", nargs="*", help="file hoặc thư mục (mặc định: data/)")
    parser.add_argument("--force", action="store_true", help="nạp lại cả file không đổi")
    parser.add_argument("--kind", choices=KINDS, default=None,
                        help="loại tài liệu (mặc định: tự nhận diện theo tên/tiêu đề)")
    return parser.parse_args(arguments)


def main(arguments):
    options = parse_arguments(arguments)
    paths = find_documents(options.paths or [str(DEFAULT_FOLDER)])
    client = ollama_client()
    try:
        key = current_pipeline_key(client)
    except ServiceError as failure:
        print_service_error(failure)
        return EXIT_SERVICE_DOWN
    converter = build_converter()
    store_client = build_client()
    table = open_chunks(store_client, build_sparse_embedder())
    return run(paths, converter, build_embedder(), table, open_files(store_client), key,
               force=options.force, kind=options.kind)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
