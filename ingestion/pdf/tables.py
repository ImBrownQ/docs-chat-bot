import pymupdf

from ingestion.pdf.geometry import to_visual_rect
from ingestion.pdf.models import LayoutItem
from ingestion.text_cleaning import clean_text

MIN_TABLE_ROWS = 2
MIN_TABLE_COLUMNS = 2


def clean_cell(cell):
    """None (merged cell) becomes empty, newlines become spaces, '|' is escaped for markdown."""
    text = clean_text(cell or "")
    return text.replace("|", r"\|")


def format_row(cells):
    return "| " + " | ".join(cells) + " |"


def column_has_text(rows, column):
    for row in rows:
        if column < len(row) and row[column]:
            return True
    return False


def drop_empty_columns(rows):
    column_count = max(len(row) for row in rows)
    kept_columns = []
    for column in range(column_count):
        if column_has_text(rows, column):
            kept_columns.append(column)

    result = []
    for row in rows:
        padded_row = row + [""] * (column_count - len(row))
        result.append([padded_row[column] for column in kept_columns])
    return result


def table_to_markdown(raw_rows):
    """Cells to markdown, first row as header. None when it is smaller than 2x2 (not a real table)."""
    rows = []
    for raw_row in raw_rows:
        row = [clean_cell(cell) for cell in raw_row]
        if any(row):
            rows.append(row)
    if not rows:
        return None

    rows = drop_empty_columns(rows)
    if len(rows) < MIN_TABLE_ROWS or len(rows[0]) < MIN_TABLE_COLUMNS:
        return None

    separator = ["---"] * len(rows[0])
    markdown_lines = [format_row(rows[0]), format_row(separator)]
    for row in rows[1:]:
        markdown_lines.append(format_row(row))
    return "\n".join(markdown_lines)


def extract_tables(page, warnings):
    """Returns (raw table rects, table LayoutItems). A failure on one page is recorded, not raised."""
    try:
        found_tables = page.find_tables().tables
    except Exception as error:  # one bad page must not kill the whole document
        message = f"page {page.number + 1}: find_tables failed ({error}); table text kept as plain text"
        warnings.append(message)
        return [], []

    table_rects = []
    table_items = []
    for table in found_tables:
        markdown = table_to_markdown(table.extract())
        if markdown is None:
            continue
        raw_rect = pymupdf.Rect(table.bbox)
        visual_rect = to_visual_rect(raw_rect, page.rotation_matrix)
        table_rects.append(raw_rect)
        table_items.append(LayoutItem("table", markdown, visual_rect))
    return table_rects, table_items
