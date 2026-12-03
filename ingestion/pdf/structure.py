import re
from collections import Counter
from dataclasses import dataclass

import pymupdf

from ingestion.pdf.geometry import center_y, union_rects
from ingestion.pdf.models import LayoutItem

HEADING_SIZE_RATIO = 1.2            # font at least 1.2x the body font is a heading
MAX_SIZE_HEADING_LENGTH = 200
MAX_BOLD_HEADING_LENGTH = 100
BULLET_PATTERN = re.compile(r"^\s*([•▪◦●■·\-–*]|\d{1,3}[.)])\s+")
SENTENCE_END = (".", ":", ";", ",", "!", "?")
PARAGRAPH_END = (".", ":", "!", "?")
MIN_LINE_PITCH_RATIO = 0.5          # distance between line centers, relative to the font size
MAX_LINE_PITCH_RATIO = 1.7          # (font size, unlike box height, does not vary with pymupdf settings)
INDENT_TOLERANCE = 2                # points


@dataclass
class LineGroup:
    level: int                      # 0 = body text, 1+ = heading level
    lines: list


def body_font_size(pages):
    """Most common font size by character count (tables, figures and headers are already excluded)."""
    chars_per_size = Counter()
    for page in pages:
        for line in page.lines:
            chars_per_size[line.font_size] += len(line.text)
    if not chars_per_size:
        return 0.0
    return chars_per_size.most_common(1)[0][0]


def heading_levels_by_size(pages, body_size):
    """Maps each font size >= 1.2x body to a level; the largest size is level 1."""
    heading_sizes = set()
    for page in pages:
        for line in page.lines:
            if line.font_size >= body_size * HEADING_SIZE_RATIO:
                heading_sizes.add(line.font_size)

    levels = {}
    for index, size in enumerate(sorted(heading_sizes, reverse=True)):
        levels[size] = index + 1
    return levels


def is_bold_heading(line):
    """Body-size bold one-liner without sentence punctuation, e.g. a sub-heading."""
    if not line.is_bold or line.lines_in_block != 1:
        return False
    if len(line.text) > MAX_BOLD_HEADING_LENGTH:
        return False
    if line.text.endswith(SENTENCE_END):
        return False
    return BULLET_PATTERN.match(line.text) is None


def heading_level(line, body_size, size_levels):
    is_large = line.font_size >= body_size * HEADING_SIZE_RATIO
    if is_large and len(line.text) <= MAX_SIZE_HEADING_LENGTH:
        return size_levels[line.font_size]
    if is_bold_heading(line):
        return len(size_levels) + 1     # lowest level, below every size-based heading
    return 0


def is_wrapped_continuation(previous, line):
    """Some PDFs store every line as its own block: is this line the rest of the previous paragraph?"""
    if previous.font_size != line.font_size or previous.is_bold != line.is_bold:
        return False
    if abs(previous.visual_rect.x0 - line.visual_rect.x0) > INDENT_TOLERANCE:
        return False
    if previous.text.endswith(PARAGRAPH_END) or BULLET_PATTERN.match(line.text):
        return False
    pitch = center_y(line) - center_y(previous)
    return MIN_LINE_PITCH_RATIO * line.font_size <= pitch <= MAX_LINE_PITCH_RATIO * line.font_size


def belongs_to_group(group, line, level):
    if group.level != level:
        return False
    previous = group.lines[-1]
    if previous.block_index == line.block_index:
        return True
    return level == 0 and is_wrapped_continuation(previous, line)


def group_lines(lines, body_size, size_levels):
    """Consecutive lines of one level form a group if they share a block or continue a paragraph."""
    groups = []
    for line in lines:
        level = heading_level(line, body_size, size_levels)
        if groups and belongs_to_group(groups[-1], line, level):
            groups[-1].lines.append(line)
        else:
            groups.append(LineGroup(level, [line]))
    return groups


def segment_to_item(segment):
    text = " ".join(line.text for line in segment)
    visual_rect = union_rects([line.visual_rect for line in segment])
    is_bullet = BULLET_PATTERN.match(text) is not None
    kind = "bullet" if is_bullet else "paragraph"
    return LayoutItem(kind, text, visual_rect)


def split_at_bullets(lines):
    """A line that starts with a bullet marker begins a new item; other lines continue the current one."""
    items = []
    segment = []
    for line in lines:
        starts_bullet = BULLET_PATTERN.match(line.text) is not None
        if starts_bullet and segment:
            items.append(segment_to_item(segment))
            segment = []
        segment.append(line)
    items.append(segment_to_item(segment))
    return items


def group_to_items(group):
    if group.level == 0:
        return split_at_bullets(group.lines)
    text = " ".join(line.text for line in group.lines)
    visual_rect = union_rects([line.visual_rect for line in group.lines])
    return [LayoutItem("heading", text, visual_rect, group.level)]


def build_text_items(lines, body_size, size_levels):
    items = []
    for group in group_lines(lines, body_size, size_levels):
        items.extend(group_to_items(group))
    return items


def merge_bullet_items(items):
    """Consecutive bullet items become one 'list' item."""
    merged = []
    for item in items:
        if item.kind != "bullet":
            merged.append(item)
            continue

        previous = merged[-1] if merged else None
        if previous is not None and previous.kind == "list":
            previous.text += "\n" + item.text
            previous.visual_rect |= item.visual_rect
        else:
            merged.append(LayoutItem("list", item.text, pymupdf.Rect(item.visual_rect)))
    return merged
