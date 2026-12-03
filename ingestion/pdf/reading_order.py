from ingestion.pdf.geometry import reading_key

WIDE_ITEM_RATIO = 0.6               # wider than 60% of the page = full width, not a column
MIN_ITEMS_PER_COLUMN = 2            # a band is two-column only if each side has at least this many


def order_band(band, page_width):
    """A band of narrow items: read the left column fully, then the right one, if both look like columns."""
    left_items = []
    right_items = []
    for item in band:
        center_x = (item.visual_rect.x0 + item.visual_rect.x1) / 2
        if center_x < page_width / 2:
            left_items.append(item)
        else:
            right_items.append(item)

    is_two_column = len(left_items) >= MIN_ITEMS_PER_COLUMN and len(right_items) >= MIN_ITEMS_PER_COLUMN
    if is_two_column:
        return left_items + right_items
    return band


def reading_order(items, page_width):
    """Top to bottom, except bands of narrow items that form columns.
    A full-width item (title, paragraph, table) closes the current band and keeps its vertical position."""
    ordered = []
    band = []
    for item in sorted(items, key=reading_key):
        is_full_width = item.visual_rect.width > WIDE_ITEM_RATIO * page_width
        if not is_full_width:
            band.append(item)
            continue
        ordered.extend(order_band(band, page_width))
        band = []
        ordered.append(item)
    ordered.extend(order_band(band, page_width))
    return ordered
