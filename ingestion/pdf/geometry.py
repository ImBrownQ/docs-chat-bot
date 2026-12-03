import pymupdf


def to_visual_rect(raw_rect, rotation_matrix):
    return pymupdf.Rect(raw_rect) * rotation_matrix


def union_rects(rects):
    union = pymupdf.Rect(rects[0])
    for rect in rects[1:]:
        union |= rect
    return union


def center_y(thing):
    """Vertical center of anything with a visual_rect."""
    return (thing.visual_rect.y0 + thing.visual_rect.y1) / 2


def center_inside(rect, outer):
    center_x = (rect.x0 + rect.x1) / 2
    center_y = (rect.y0 + rect.y1) / 2
    return outer.x0 <= center_x <= outer.x1 and outer.y0 <= center_y <= outer.y1


def center_inside_any(rect, outers):
    for outer in outers:
        if center_inside(rect, outer):
            return True
    return False


def reading_key(thing):
    """Sort key for anything with a visual_rect: top to bottom, then left to right."""
    return (thing.visual_rect.y0, thing.visual_rect.x0)
