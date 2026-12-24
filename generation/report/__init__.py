"""Compare several documents: the fields of each one, highlights and a rough source column."""
from generation.report.build import build_report
from generation.report.highlights import add_penalty_points, shorten_highlights
from generation.report.models import (
                                      DRAFT_NOTE,
                                      FIELDS,
                                      HIGHLIGHTS_HEADING,
                                      NO_HIGHLIGHTS,
                                      NOT_IN_DOCUMENT,
                                      TABLE_HEADING,
                                      Report,
                                      ReportCell,
                                      ReportDocument,
                                      ReportField,
                                      ReportHighlight,
                                      ReportRow,
                                      row_pages,
                                      row_source_text,
)
from generation.report.word import build_report_docx

__all__ = [
    "DRAFT_NOTE",
    "FIELDS",
    "HIGHLIGHTS_HEADING",
    "NO_HIGHLIGHTS",
    "NOT_IN_DOCUMENT",
    "Report",
    "ReportCell",
    "ReportDocument",
    "ReportField",
    "ReportHighlight",
    "ReportRow",
    "TABLE_HEADING",
    "add_penalty_points",
    "build_report",
    "build_report_docx",
    "row_pages",
    "row_source_text",
    "shorten_highlights",
]
