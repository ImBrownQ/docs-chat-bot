"""Parse PDF, DOCX, PPTX and XLSX files into the intermediate representation."""
import glob
import sys
from pathlib import Path

from ingestion.documents.converter import build_converter
from ingestion.documents.diagnostics import collected_docling_warnings, status_warnings
from ingestion.documents.elements import elements_from_document
from ingestion.documents.file_type import check_content
from ingestion.documents.pages import garbled_pages, nonblank_pages, pages_without_text, pdf_page_numbers
from ingestion.models import ParsedDocument, ParseError

SUPPORTED_SUFFIXES = (".pdf", ".docx", ".pptx", ".xlsx")
NO_TEXT_WARNING = "no text was extracted from the file"
EMPTY_PAGES_WARNING = "pages with visible content but no extracted text: {pages}"
GARBLED_WARNING = "garbled text (broken font mapping) on pages: {pages}"
WHOLE_FILE = "whole file"
PREVIEW_CHARS = 70
SECTION_CHARS = 40


def check_input(path):
    file = Path(path)
    if file.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ParseError(f"{path}: unsupported file type, expected one of {', '.join(SUPPORTED_SUFFIXES)}")
    if not file.is_file():
        raise ParseError(f"{path}: file not found")
    check_content(path)


def document_title(elements, path):
    for element in elements:
        if element.kind == "heading":
            return element.text
    return Path(path).stem


def check_pages(path, document, elements):
    """(page count, pages that lost their content). Only PDF pages can be looked at."""
    if Path(path).suffix.lower() != ".pdf":
        return len(document.pages), []
    try:
        page_numbers = pdf_page_numbers(path)       # the file's own count: a failed page may be missing
        silent_pages = pages_without_text(page_numbers, elements)
        empty_pages = nonblank_pages(path, silent_pages)
    except Exception as failure:
        raise ParseError(f"{path}: {failure}") from failure
    return len(page_numbers), empty_pages


def listed_pages(pages):
    names = [WHOLE_FILE if page is None else str(page) for page in pages]
    return ", ".join(names)


def collect_warnings(elements, empty_pages, garbled):
    warnings = []
    if not elements:
        warnings.append(NO_TEXT_WARNING)
    if empty_pages:
        warnings.append(EMPTY_PAGES_WARNING.format(pages=listed_pages(empty_pages)))
    if garbled:
        warnings.append(GARBLED_WARNING.format(pages=listed_pages(garbled)))
    return warnings


def convert(path, converter):
    """(Docling document, warnings Docling raised while producing it)."""
    try:
        with collected_docling_warnings() as logged:
            result = converter.convert(path)
        document = result.document
    except Exception as failure:
        raise ParseError(f"{path}: {failure}") from failure
    return document, status_warnings(result) + logged


def parse_document(path, converter):
    check_input(path)
    document, docling_warnings = convert(path, converter)
    elements = elements_from_document(document, path)
    page_count, silent_pages = check_pages(path, document, elements)
    garbled = garbled_pages(elements)
    garbled_numbers = {page for page in garbled if page is not None}
    empty_pages = sorted(set(silent_pages) | garbled_numbers)
    warnings = collect_warnings(elements, silent_pages, garbled) + docling_warnings
    title = document_title(elements, path)
    return ParsedDocument(path, title, page_count, elements, empty_pages, warnings)


def print_document(result):
    print(f"\n=== {result.source} | pages={result.page_count} | elements={len(result.elements)} "
          f"| empty={result.empty_pages} | warn={result.warnings}")
    for element in result.elements:
        section = " > ".join(element.heading_path)[:SECTION_CHARS]
        preview = element.text[:PREVIEW_CHARS]
        print(f"[p{element.page} {element.kind:9}] {section:{SECTION_CHARS}} | {preview!r}")


def supported_files(folder):
    paths = sorted(glob.glob(f"{folder}/*"))
    return [path for path in paths if Path(path).suffix.lower() in SUPPORTED_SUFFIXES]


def main(arguments):
    converter = build_converter()
    for path in arguments or supported_files("data"):
        try:
            result = parse_document(path, converter)
        except ParseError as failure:
            print(f"\n!!! {failure}")
            continue
        print_document(result)


if __name__ == "__main__":
    main(sys.argv[1:])
