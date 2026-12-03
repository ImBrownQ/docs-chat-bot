"""PDF to a list of structured elements, ready for chunking, embedding and the vector DB.

Each Element carries its page, kind (heading|paragraph|list|table|figure) and heading_path, so the
chunker can split on semantic boundaries and every vector can carry page and section metadata.
"""
import glob
import sys
from collections import Counter

import pymupdf

from ingestion.pdf.boilerplate import remove_boilerplate
from ingestion.pdf.borderless_tables import extract_borderless_tables
from ingestion.pdf.figures import extract_figures
from ingestion.pdf.geometry import center_inside_any, to_visual_rect
from ingestion.pdf.models import (
    Element,
    PageContent,
    PageGeometry,
    ParsedPdf,
    PdfParseError,
    TextLine,
)
from ingestion.pdf.reading_order import reading_order
from ingestion.pdf.structure import (
    body_font_size,
    build_text_items,
    heading_levels_by_size,
    merge_bullet_items,
)
from ingestion.pdf.tables import extract_tables
from ingestion.text_cleaning import clean_text, is_garbled

BOLD_FLAG = 16                      # PyMuPDF span flag bit for bold
FONT_SIZE_PRECISION = 1
BBOX_PRECISION = 1
MIN_PAGE_CHARS = 20                 # a page with images and fewer chars than this needs OCR


def is_bold_line(visible_spans):
    if not visible_spans:
        return False
    for span in visible_spans:
        if not span["flags"] & BOLD_FLAG:
            return False
    return True


def dominant_font_size(visible_spans):
    chars_per_size = Counter()
    for span in visible_spans:
        size = round(span["size"], FONT_SIZE_PRECISION)
        chars_per_size[size] += len(span["text"].strip())
    if not chars_per_size:
        return 0.0
    return chars_per_size.most_common(1)[0][0]


def build_text_line(raw_line, block_index, rotation_matrix):
    """None when the line has no visible text."""
    all_spans = raw_line["spans"]
    text = clean_text("".join(span["text"] for span in all_spans))
    if not text:
        return None

    visible_spans = [span for span in all_spans if span["text"].strip()]
    raw_rect = pymupdf.Rect(raw_line["bbox"])
    return TextLine(
        raw_rect=raw_rect,
        visual_rect=to_visual_rect(raw_rect, rotation_matrix),
        text=text,
        font_size=dominant_font_size(visible_spans),
        block_index=block_index,
        is_bold=is_bold_line(visible_spans),
    )


def extract_text_lines(page):
    text_dict = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    lines = []
    for block_index, block in enumerate(text_dict["blocks"]):
        for raw_line in block.get("lines", []):
            line = build_text_line(raw_line, block_index, page.rotation_matrix)
            if line is not None:
                lines.append(line)
    return lines


def drop_lines_inside(lines, rects):
    kept_lines = []
    for line in lines:
        if not center_inside_any(line.raw_rect, rects):
            kept_lines.append(line)
    return kept_lines


def count_lines_per_block(lines):
    lines_per_block = Counter(line.block_index for line in lines)
    for line in lines:
        line.lines_in_block = lines_per_block[line.block_index]


def extract_page(page, warnings):
    lines = extract_text_lines(page)
    raw_text = "\n".join(line.text for line in lines)

    table_rects, table_items = extract_tables(page, warnings)
    lines, figure_items = extract_figures(page, lines, table_rects)
    lines = drop_lines_inside(lines, table_rects)
    lines, borderless_items = extract_borderless_tables(lines)
    table_items.extend(borderless_items)
    count_lines_per_block(lines)

    geometry = PageGeometry(page.number + 1, page.rect.width, page.rect.height, bool(page.get_images()))
    return PageContent(geometry, lines, table_items, figure_items, raw_text)


def open_pdf(path, password):
    try:
        doc = pymupdf.open(path)
    except Exception as error:
        raise PdfParseError(f"cannot open {path}: {error}") from error

    if not doc.needs_pass:
        return doc
    if password and doc.authenticate(password):
        return doc
    doc.close()
    raise PdfParseError(f"{path} is encrypted: missing or wrong password")


def update_heading_stack(heading_stack, heading_item):
    """Pop headings of the same or lower rank, then push this one. Each entry is (level, title)."""
    while heading_stack and heading_stack[-1][0] >= heading_item.level:
        heading_stack.pop()
    heading_stack.append((heading_item.level, heading_item.text))


def needs_ocr(page, text_chars):
    if is_garbled(page.raw_text):
        return True
    return text_chars < MIN_PAGE_CHARS and page.geometry.has_images


def add_page_elements(result, page, items, heading_stack):
    text_chars = 0
    for item in items:
        if item.kind == "heading":
            update_heading_stack(heading_stack, item)
        text_chars += len(item.text)
        heading_path = tuple(title for _, title in heading_stack)
        bbox = tuple(round(value, BBOX_PRECISION) for value in item.visual_rect)
        element = Element(result.source, page.geometry.number, item.kind, item.text, heading_path, bbox)
        result.elements.append(element)

    if needs_ocr(page, text_chars):
        result.needs_ocr_pages.append(page.geometry.number)


def parse_pdf(path, password=None):
    """Parse a PDF into elements in reading order. Raises PdfParseError if it cannot be opened."""
    with open_pdf(path, password) as doc:
        title = (doc.metadata or {}).get("title") or ""
        result = ParsedPdf(path, title, len(doc))
        pages = []
        for page in doc:
            pages.append(extract_page(page, result.warnings))

    remove_boilerplate(pages)
    body_size = body_font_size(pages)
    size_levels = heading_levels_by_size(pages, body_size)

    heading_stack = []
    for page in pages:
        text_items = build_text_items(page.lines, body_size, size_levels)
        all_items = text_items + page.table_items + page.figure_items
        ordered_items = reading_order(all_items, page.geometry.width)
        items = merge_bullet_items(ordered_items)
        add_page_elements(result, page, items, heading_stack)
    return result


def main(paths):
    for path in paths:
        result = parse_pdf(path)
        print(f"\n=== {path} | pages={result.page_count} | elements={len(result.elements)} "
              f"| ocr={result.needs_ocr_pages} | warn={result.warnings}")
        for element in result.elements:
            section = " > ".join(element.heading_path)[:40]
            print(f"[p{element.page} {element.kind:9}] {section:40} | {element.text[:70]!r}")


if __name__ == "__main__":
    main(sys.argv[1:] or sorted(glob.glob("data/*.pdf")))
