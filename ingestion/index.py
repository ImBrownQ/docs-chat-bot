"""Index documents: python -m ingestion.index [file|folder ...] (default: the project's data folder).
Each file is parsed, chunked, embedded and stored; a file that fails is reported and the others go on."""
import dataclasses
import sys
from dataclasses import dataclass
from pathlib import Path

from ingestion.chunking import chunk_document, embedding_text
from ingestion.documents.converter import build_converter
from ingestion.documents.parser import SUPPORTED_SUFFIXES, parse_document
from ingestion.embedding import OllamaEmbedder, OllamaError, ollama_client
from ingestion.models import ParseError
from ingestion.settings import DB_PATH, PROJECT_ROOT
from ingestion.store import open_table, replace_source

DEFAULT_FOLDER = PROJECT_ROOT / "data"
EXIT_OK = 0
EXIT_OLLAMA_DOWN = 1            # every later file would fail the same way, so the run stops
EXIT_SOME_FILES_FAILED = 2      # the other files were indexed
FAILURE_MARK = "!!!"
FIX_HINT_LABEL = "Cách sửa:"
NO_TEXT_REASON = "no text extracted; the store keeps what it had for this file"


@dataclass(frozen=True)
class IndexResult:
    source: str
    chunk_count: int
    warnings: tuple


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
        vectors = embedder.embed(texts)
        replace_source(table, chunks, vectors)
    return IndexResult(source, len(chunks), tuple(document.warnings))


def print_result(result):
    if result.chunk_count:
        print(f"{result.source}: {result.chunk_count} chunk")
    else:
        print(f"{FAILURE_MARK} {result.source}: {NO_TEXT_REASON}")
    for warning in result.warnings:
        print(f"  ⚠ {warning}")


def run(paths, converter, embedder, table, root=PROJECT_ROOT):
    """Returns the exit code."""
    failed_count = 0
    chunk_count = 0
    for path in paths:
        try:
            result = index_file(path, converter, embedder, table, root)
        except ParseError as failure:
            print(f"{FAILURE_MARK} {failure}")
            failed_count += 1
            continue
        except OllamaError as failure:
            print(f"{FAILURE_MARK} {failure}")
            if failure.hint:
                print(f"{FIX_HINT_LABEL} {failure.hint}")
            return EXIT_OLLAMA_DOWN
        print_result(result)
        chunk_count += result.chunk_count
        if not result.chunk_count:
            failed_count += 1
    print(f"Done: {len(paths)} files, {chunk_count} chunks stored, failed: {failed_count}")
    if failed_count:
        return EXIT_SOME_FILES_FAILED
    return EXIT_OK


def main(arguments):
    paths = find_documents(arguments or [str(DEFAULT_FOLDER)])
    converter = build_converter()
    embedder = OllamaEmbedder(ollama_client())
    table = open_table(DB_PATH)
    return run(paths, converter, embedder, table)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
