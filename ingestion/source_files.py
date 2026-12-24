"""Read the original file behind a stored source, for the download button in the source card."""
from pathlib import Path

from ingestion.settings import PROJECT_ROOT


def read_source(source, root=PROJECT_ROOT):
    """The file's bytes, or None when it is missing or a relative path outside the project."""
    path = Path(source)
    if path.is_absolute():
        return readable_bytes(path)
    root_path = Path(root).resolve()
    resolved = (root_path / path).resolve()
    if not resolved.is_relative_to(root_path):
        return None
    return readable_bytes(resolved)


def readable_bytes(path):
    try:
        return path.read_bytes()
    except OSError:
        return None
