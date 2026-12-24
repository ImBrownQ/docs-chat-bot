"""Build a comparison report: extract each document's fields, then compare the rows."""
from generation.report.extract import extract_cells
from generation.report.highlights import compare_highlights
from generation.report.models import FIELDS, Report, ReportRow


def extract_row(document, number, fields, chat):
    cells = extract_cells(document.chunks, fields, chat)
    return ReportRow(number=number, source=document.source, title=document.title, cells=cells)


def build_report(documents, chat, fields=FIELDS):
    rows = []
    for number, document in enumerate(documents, 1):
        rows.append(extract_row(document, number, fields, chat))
    rows = tuple(rows)
    highlights = compare_highlights(rows, fields, chat) if rows else ()
    return Report(fields=tuple(fields), rows=rows, highlights=highlights, documents=tuple(documents))
