"""Parse PDF, DOCX, PPTX and XLSX files into the intermediate representation."""
import glob
import sys
from pathlib import Path

from docling_core.types.doc import TableItem

from ingestion.documents.converter import build_converter
from ingestion.documents.diagnostics import collected_docling_warnings, status_warnings
from ingestion.documents.elements import elements_from_document
from ingestion.documents.file_type import check_content
from ingestion.documents.pages import garbled_pages, nonblank_pages, pages_without_text, pdf_page_numbers
from ingestion.models import ParsedDocument, ParseError
from ingestion.text_cleaning import clean_text

SUPPORTED_SUFFIXES = (".pdf", ".docx", ".pptx", ".xlsx")
NO_TEXT_WARNING = "no text was extracted from the file"
EMPTY_PAGES_WARNING = "pages with visible content but no extracted text: {pages}"
GARBLED_WARNING = "garbled text (broken font mapping) on pages: {pages}"
WHOLE_FILE = "whole file"
PREVIEW_CHARS = 70
MAX_TITLE_CHARS = 120
SECTION_CHARS = 40


def check_input(path):
    file = Path(path)
    if file.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ParseError(f"{path}: unsupported file type, expected one of {', '.join(SUPPORTED_SUFFIXES)}")
    if not file.is_file():
        raise ParseError(f"{path}: file not found")
    check_content(path)


def column_span(item):
    """(sheet, first column, last column): Docling gives spreadsheet boxes in column units, the sheet as page."""
    if not item.prov:
        return None
    provenance = item.prov[0]
    return provenance.page_no, provenance.bbox.l, provenance.bbox.r


def merged_first_row(table_item):
    table = table_item.data
    first_row = [cell for cell in table.table_cells if cell.start_row_offset_idx == 0]
    if len(first_row) == 1 and table.num_cols > 1 and first_row[0].col_span == table.num_cols:
        return clean_text(first_row[0].text) or None
    return None


def label_text(item):
    """Text that may title the table under it: a text item, or a table that is a single merged row."""
    if not isinstance(item, TableItem):
        return clean_text(getattr(item, "text", ""))
    if item.data.num_rows == 1:
        return merged_first_row(item) or ""
    return ""


def spreadsheet_title(document):
    """From Docling's structure, a text over every column of the first table with data: a first row merged over
    every column, or the only text before that table, on its sheet and over its columns (blank rows between are
    fine: a title row often has one under it). Else None."""
    label = None
    for item, _depth in document.iterate_items():
        text = label_text(item)
        if text:
            if label is not None:
                return None             # more text before any table: not a title over a table
            label = item
            continue
        if not isinstance(item, TableItem):
            continue
        if label is None:
            return merged_first_row(item)
        if column_span(label) is not None and column_span(label) == column_span(item):
            return label_text(label)
        return None
    return None


def looks_like_title(text):
    """A merged year or a long note over the table is not a name: the title prefixes every chunk's embedding."""
    has_letters = any(character.isalpha() for character in text)
    return has_letters and len(text) <= MAX_TITLE_CHARS


def document_title(elements, path, document=None):
    """The first heading; without one, an XLSX file's title (spreadsheet_title); else the file name."""
    for element in elements:
        if element.kind == "heading":
            return element.text
    if document is not None and Path(path).suffix.lower() == ".xlsx":
        title = spreadsheet_title(document)
        if title and looks_like_title(title):
            return title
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
    title = document_title(elements, path, document)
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
