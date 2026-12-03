import pymupdf

from ingestion.pdf.models import TextLine

LINE_HEIGHT = 10


def make_line(text, x, y, block, size=10.0, bold=False, height=LINE_HEIGHT):
    top = y + (LINE_HEIGHT - height) / 2
    rect = pymupdf.Rect(x, top, x + 6 * len(text), top + height)
    return TextLine(rect, rect, text, size, block, bold)
