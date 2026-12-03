import math
import re
from collections import Counter

MARGIN_TOP_RATIO = 0.12             # header zone: top 12% of the page
MARGIN_BOTTOM_RATIO = 0.90          # footer zone: bottom 10% of the page
REPEAT_RATIO = 0.6                  # margin line on at least 60% of pages is header/footer
MIN_REPEAT_PAGES = 2                # one page has no repetition signal, so nothing is removed


def margin_key(line, page_height):
    """Digit-normalized text of a line in the header/footer zone, else None.
    'Trang 1' and 'Trang 2' both become 'trang #' so they count as the same line."""
    in_header_zone = line.visual_rect.y1 < MARGIN_TOP_RATIO * page_height
    in_footer_zone = line.visual_rect.y0 > MARGIN_BOTTOM_RATIO * page_height
    if not (in_header_zone or in_footer_zone):
        return None
    return re.sub(r"\d+", "#", line.text).lower()


def find_boilerplate_keys(pages):
    pages_per_key = Counter()
    for page in pages:
        keys_on_page = set()
        for line in page.lines:
            key = margin_key(line, page.geometry.height)
            if key is not None:
                keys_on_page.add(key)
        pages_per_key.update(keys_on_page)

    required_pages = max(MIN_REPEAT_PAGES, math.ceil(REPEAT_RATIO * len(pages)))
    return {key for key, page_count in pages_per_key.items() if page_count >= required_pages}


def remove_boilerplate(pages):
    boilerplate_keys = find_boilerplate_keys(pages)
    for page in pages:
        kept_lines = []
        for line in page.lines:
            if margin_key(line, page.geometry.height) not in boilerplate_keys:
                kept_lines.append(line)
        page.lines = kept_lines
