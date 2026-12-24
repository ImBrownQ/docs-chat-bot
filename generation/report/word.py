"""Write a draft report to a Word file: warning, highlights, comparison table and chart images."""
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.shared import Inches

from generation.report.models import ReportHighlight, row_source_text

TITLE = "Báo cáo so sánh"
DRAFT_NOTE = "Bản nháp do máy lập. Hãy đối chiếu số tiền và ngày với trang gốc trước khi gửi đi."
HIGHLIGHTS_HEADING = "Điểm cần chú ý"
TABLE_HEADING = "Bảng so sánh"
CHARTS_HEADING = "Biểu đồ"
NO_HIGHLIGHTS = "Chưa đủ thông tin để nêu điểm cần chú ý."
DOCUMENT_HEADER = "Tài liệu"
SOURCE_HEADER = "Nguồn"
CHART_WIDTH_INCHES = 6


def name_for(row, names):
    return names.get(row.source) or row.title or Path(row.source).name


def document_names(report, names):
    return [name_for(row, names) for row in report.rows]


def add_table(document, report, names):
    table = document.add_table(rows=1, cols=len(report.fields) + 2)
    table.style = "Table Grid"
    headers = [DOCUMENT_HEADER, *[field.label for field in report.fields], SOURCE_HEADER]
    for cell, label in zip(table.rows[0].cells, headers, strict=True):
        cell.text = label
    for row in report.rows:
        cells = table.add_row().cells
        cells[0].text = name_for(row, names)
        for cell, report_cell in zip(cells[1:-1], row.cells, strict=True):
            cell.text = report_cell.value
        cells[-1].text = row_source_text(row)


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
