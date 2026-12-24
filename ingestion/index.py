"""Index documents: python -m ingestion.index [--force] [file|folder ...] (default: the project's data folder).
Each file is parsed, chunked, embedded and stored; a file that fails is reported and the others go on.
A file whose content and pipeline are unchanged since its last successful indexing is skipped."""
import argparse
import sys
from pathlib import Path

from ingestion.document_kind import KINDS
from ingestion.documents.converter import build_converter
from ingestion.documents.parser import SUPPORTED_SUFFIXES
from ingestion.embedding import build_embedder, build_sparse_embedder
from ingestion.errors import ServiceError
from ingestion.file_status import open_files
from ingestion.fingerprint import current_pipeline_key
from ingestion.indexing import (
    DEFAULT_FOLDER,
    EXIT_OK,
    EXIT_SERVICE_DOWN,
    EXIT_SOME_FILES_FAILED,
    FAILURE_MARK,
    FIX_HINT_LABEL,
    NO_TEXT_REASON,
    SKIPPED,
    SKIPPED_MARK,
    FileRecord,
    IndexJob,
    IndexResult,
    hash_or_empty,
    index_and_record,
    index_file,
    now_text,
    print_result,
    print_service_error,
    record,
    run,
    source_name,
    status_of,
)
from ingestion.ollama import ollama_client
from ingestion.qdrant import build_client
from ingestion.settings import PROJECT_ROOT
from ingestion.store import open_chunks

__all__ = [
    "DEFAULT_FOLDER",
    "EXIT_OK",
    "EXIT_SERVICE_DOWN",
    "EXIT_SOME_FILES_FAILED",
    "FAILURE_MARK",
    "FIX_HINT_LABEL",
    "FileRecord",
    "IndexJob",
    "IndexResult",
    "NO_TEXT_REASON",
    "SKIPPED",
    "SKIPPED_MARK",
    "find_documents",
    "hash_or_empty",
    "index_and_record",
    "index_file",
    "main",
    "now_text",
    "parse_arguments",
    "print_result",
    "print_service_error",
    "record",
    "run",
    "source_name",
    "status_of",
]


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
    store_client = build_client()
    table = open_chunks(store_client, build_sparse_embedder())
    job = IndexJob(build_converter(), build_embedder(), table, open_files(store_client), key,
                   force=options.force, root=PROJECT_ROOT, kind=options.kind)
    return run(paths, job)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
