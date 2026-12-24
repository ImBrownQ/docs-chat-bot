"""Read the original file behind a stored source, for the download button in the source card."""
from pathlib import Path

from ingestion.settings import PROJECT_ROOT


def source_path(source, root=PROJECT_ROOT):
    """The file path behind a source, or None when a relative path escapes the project."""
    path = Path(source)
    if path.is_absolute():
        return path
    root_path = Path(root).resolve()
    resolved = (root_path / path).resolve()
    if not resolved.is_relative_to(root_path):
        return None
    return resolved


def read_source(source, root=PROJECT_ROOT):
    """The file's bytes, or None when it is missing or a relative path outside the project."""
    path = source_path(source, root)
    if path is None:
        return None
    return readable_bytes(path)


def source_exists(source, root=PROJECT_ROOT):
    """Whether the original file is on disk, without reading its contents."""
    path = source_path(source, root)
    if path is None:
        return False
    return path.is_file()


def readable_bytes(path):
    try:
        return path.read_bytes()
    except OSError:
        return None
