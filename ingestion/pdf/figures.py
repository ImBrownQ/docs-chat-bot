import pymupdf

from ingestion.pdf.geometry import center_inside, reading_key, to_visual_rect
from ingestion.pdf.models import LayoutItem

MIN_FIGURE_SIZE = 60                # drawing clusters smaller than this (points) are decoration
MAX_FIGURE_PAGE_RATIO = 0.6         # a cluster covering most of the page is a background
TABLE_OVERLAP_RATIO = 0.5           # cluster overlapping a table this much is the table's border
LABEL_PAD_X = 40                    # chart labels (ticks, legend) sit outside the drawn area
LABEL_PAD_Y = 15
MAX_LABEL_LENGTH = 40               # longer lines are prose, not chart labels


def overlaps_table(rect, table_rects):
    for table_rect in table_rects:
        overlap_area = (rect & table_rect).get_area()
        smaller_area = min(rect.get_area(), table_rect.get_area())
        if overlap_area > TABLE_OVERLAP_RATIO * smaller_area:
            return True
    return False


def is_figure_candidate(rect, table_rects, page_area):
    if rect.width < MIN_FIGURE_SIZE or rect.height < MIN_FIGURE_SIZE:
        return False
    if rect.get_area() > MAX_FIGURE_PAGE_RATIO * page_area:
        return False
    return not overlaps_table(rect, table_rects)


def label_search_zone(rect):
    return pymupdf.Rect(
        rect.x0 - LABEL_PAD_X,
        rect.y0 - LABEL_PAD_Y,
        rect.x1 + LABEL_PAD_X,
        rect.y1 + LABEL_PAD_Y,
    )


def is_label_in_zone(line, zone):
    if len(line.text) >= MAX_LABEL_LENGTH:
        return False
    return center_inside(line.raw_rect, zone)


def extract_figures(page, lines, table_rects):
    """Vector-drawing clusters (charts) claim their short label lines.
    Returns (lines left over, figure LayoutItems). Only short lines are claimed so that a paragraph
    placed next to a chart stays a paragraph."""
    page_area = page.rect.get_area()
    remaining_lines = lines
    figure_items = []
    for rect in page.cluster_drawings():
        if not is_figure_candidate(rect, table_rects, page_area):
            continue
        zone = label_search_zone(rect)
        labels = [line for line in remaining_lines if is_label_in_zone(line, zone)]
        if not labels:
            continue

        remaining_lines = [line for line in remaining_lines if line not in labels]
        labels.sort(key=reading_key)
        text = " | ".join(line.text for line in labels)
        visual_rect = to_visual_rect(rect, page.rotation_matrix)
        figure_items.append(LayoutItem("figure", text, visual_rect))
    return remaining_lines, figure_items
