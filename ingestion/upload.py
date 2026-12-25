"""Files sent from the UI: save them under a safe name, then index them like the CLI does."""
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ingestion.documents.parser import SUPPORTED_SUFFIXES
from ingestion.file_status import find_status
from ingestion.indexing import IndexJob, index_and_record, source_name
from ingestion.settings import PROJECT_ROOT

WINDOWS_SEPARATOR = "\\"
MAX_NAME_BYTES = 255            # longest file name macOS and Linux file systems accept
DETAIL_SEPARATOR = "; "


class UploadError(Exception):
    """The file was refused before being saved; the message is shown to the user."""


@dataclass(frozen=True)
class UploadResult:
    source: str
    status: str             # a file_status status, or "skipped" when content and pipeline are unchanged
    chunk_count: int
    detail: str             # the failure reason or the parser warnings


def safe_file_name(name):
    """Only the last part of the name is kept, so an upload cannot write outside the upload folder.
    NFC: macOS browsers may send Vietnamese names decomposed, which would make a second file name."""
    last_part = name.replace(WINDOWS_SEPARATOR, "/").split("/")[-1]
    clean_name = unicodedata.normalize("NFC", last_part).strip()
    path = Path(clean_name)
    if path.suffix.lower() not in SUPPORTED_SUFFIXES or not path.stem:
        supported = ", ".join(SUPPORTED_SUFFIXES)
        raise UploadError(f"{name or '(không tên)'}: chỉ nhận file {supported}.")
    if not clean_name.isprintable() or len(clean_name.encode()) > MAX_NAME_BYTES:
        raise UploadError(f"{clean_name!r}: tên file có ký tự lạ hoặc quá dài, hãy đổi tên rồi tải lại.")
    return clean_name


def save_upload(name, content, folder):
    """A file with the same name is replaced; indexing then sees whether its content changed."""
    target = Path(folder) / safe_file_name(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return target


def result_of(path, status, chunk_count, files_table, root):
    source = source_name(path, root)
    saved = find_status(files_table, source)
    detail = ""
    if saved is not None:
        detail = saved.reason or DETAIL_SEPARATOR.join(saved.warnings)
    return UploadResult(source, status, chunk_count, detail)


def index_uploads(paths, converter, embedder, table, files_table, key, root=PROJECT_ROOT, kind=None,
                  auto_kind=False):
    """Yields one result per file as soon as it is indexed, so the files done before an error are known.
    auto_kind: the user chose automatic detection, so a saved chosen kind is guessed again.
    OllamaError is not caught: every later file would fail the same way."""
    job = IndexJob(converter, embedder, table, files_table, key, root=root, kind=kind, auto_kind=auto_kind)
    for path in paths:
        status, chunk_count = index_and_record(path, job)
        yield result_of(path, status, chunk_count, files_table, root)
