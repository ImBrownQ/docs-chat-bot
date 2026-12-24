"""Write a draft report to a Word file: warning, highlights, comparison table and chart images."""
from io import BytesIO

from docx import Document
from docx.shared import Inches

from generation.report.models import DRAFT_NOTE, HIGHLIGHTS_HEADING, NO_HIGHLIGHTS, TABLE_HEADING, ReportHighlight
from generation.report.table import row_name, table_headers, table_rows

TITLE = "Báo cáo so sánh"
CHARTS_HEADING = "Biểu đồ"
CHART_WIDTH_INCHES = 6


def document_names(report, names):
    return [row_name(row, names) for row in report.rows]


def add_table(document, report, names):
    headers = table_headers(report)
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for cell, label in zip(table.rows[0].cells, headers, strict=True):
        cell.text = label
    for values in table_rows(report, names):
        cells = table.add_row().cells
        for cell, value in zip(cells, values, strict=True):
            cell.text = value


def add_charts(document, chart_images):
    if not chart_images:
        return
    document.add_heading(CHARTS_HEADING, level=1)
    for caption, image_bytes in chart_images:
        if caption:
            document.add_paragraph(caption)
        document.add_picture(BytesIO(image_bytes), width=Inches(CHART_WIDTH_INCHES))


def build_report_docx(report, names, chart_images=()):
    document = Document()
    document.add_heading(TITLE, level=0)
    subtitle = ", ".join(document_names(report, names))
    if subtitle:
        document.add_paragraph(subtitle)
    document.add_paragraph(DRAFT_NOTE)
    document.add_heading(HIGHLIGHTS_HEADING, level=1)
    highlights = report.highlights or (ReportHighlight(NO_HIGHLIGHTS, ()),)
    for highlight in highlights:
        document.add_paragraph(highlight.text, style="List Bullet")
    document.add_heading(TABLE_HEADING, level=1)
    add_table(document, report, names)
    add_charts(document, chart_images)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
