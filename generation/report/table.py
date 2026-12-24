"""Rows of a comparison report, shared by the page table and the Word export."""
from pathlib import Path

from generation.report.models import row_source_text

DOCUMENT_HEADER = "Tài liệu"
SOURCE_HEADER = "Nguồn"


def row_name(row, names):
    return names.get(row.source) or row.title or Path(row.source).name


def table_headers(report):
    return [DOCUMENT_HEADER, *[field.label for field in report.fields], SOURCE_HEADER]


def table_rows(report, names):
    rows = []
    for row in report.rows:
        cells = [row_name(row, names)]
        cells.extend(cell.value for cell in row.cells)
        cells.append(row_source_text(row))
        rows.append(cells)
    return rows
