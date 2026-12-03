"""Recognize a file by its first bytes, so a wrong suffix or a locked file gets a clear error."""
from pathlib import Path

from ingestion.models import ParseError

PDF_SIGNATURE = b"%PDF-"
ZIP_SIGNATURE = b"PK\x03\x04"                               # DOCX, PPTX, XLSX are zip archives
OLE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")          # encrypted Office files and old .doc/.xls/.ppt
PDF_SEARCH_BYTES = 1024                                    # readers accept junk before the PDF header
EXPECTED_TYPE = {".pdf": "pdf", ".docx": "office", ".pptx": "office", ".xlsx": "office"}
TYPE_NAMES = {"pdf": "PDF", "office": "an Office (zip) file", "unknown": "unrecognized"}


def content_type(path):
    """'pdf', 'office', 'protected-office' or 'unknown'."""
    try:
        with open(path, "rb") as file:
            head = file.read(PDF_SEARCH_BYTES)
    except OSError as failure:
        raise ParseError(f"{path}: cannot read file: {failure}") from failure
    if head.startswith(ZIP_SIGNATURE):
        return "office"
    if head.startswith(OLE_SIGNATURE):
        return "protected-office"
    if PDF_SIGNATURE in head:
        return "pdf"
    return "unknown"


def check_content(path):
    found = content_type(path)
    expected = EXPECTED_TYPE.get(Path(path).suffix.lower())
    if found == expected:
        return
    if found == "protected-office":
        raise ParseError(f"{path}: password-protected or legacy binary Office file; "
                         "save it as an unprotected .docx, .pptx or .xlsx")
    raise ParseError(f"{path}: content is {TYPE_NAMES[found]}, which does not match the file name")
