"""What Docling reports besides the document: lost cells and failed pages must reach the caller."""
import contextlib
import logging
from pathlib import Path

LIBRARY_PREFIX = "docling"          # docling, docling_core, docling_ibm_models, docling_parse
SUCCESS_STATUS = "success"


class DoclingWarningCollector(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.messages = []

    def emit(self, record):
        # Some Docling loggers are named after a class, so the source file identifies the library.
        folders = Path(record.pathname).parts
        if any(folder.startswith(LIBRARY_PREFIX) for folder in folders):
            message = f"docling: {record.getMessage()}"
            if message not in self.messages:
                self.messages.append(message)


@contextlib.contextmanager
def collected_docling_warnings():
    """The list of Docling warnings logged inside the block."""
    # ponytail: listens on the root logger, so parallel conversions in threads would share warnings
    collector = DoclingWarningCollector()
    root = logging.getLogger()
    root.addHandler(collector)
    try:
        yield collector.messages
    finally:
        root.removeHandler(collector)


def status_warnings(result):
    """Docling returns, without raising, when only part of a file could be converted."""
    status = getattr(result, "status", SUCCESS_STATUS)
    status_name = str(getattr(status, "value", status))
    if status_name == SUCCESS_STATUS:
        return []
    warnings = [f"conversion ended with status {status_name}"]
    for error in getattr(result, "errors", []):
        warnings.append(f"docling: {error.error_message}")
    return warnings
