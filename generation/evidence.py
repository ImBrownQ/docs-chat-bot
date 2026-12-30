"""Prepare the found chunks for the prompt: table parts in reading order, tables without filler."""
import re

SEPARATOR_LINE = re.compile(r"^\|[\s|:-]*-{3}[\s|:-]*$")
LONG_DASHES = re.compile(r"-{3,}")
SEPARATOR_POSITION = 2          # a row of dashes further down is data


def in_table_order(chunks):
    """Parts of one table trade places so they read top to bottom; every other chunk keeps its rank."""
    positions_by_table = {}
    for position, chunk in enumerate(chunks):
        if chunk.table_id is not None:
            positions_by_table.setdefault(chunk.table_id, []).append(position)
    ordered = list(chunks)
    for positions in positions_by_table.values():
        parts = [chunks[position] for position in positions]
        parts.sort(key=lambda chunk: chunk.table_part or 0)
        for position, part in zip(positions, parts, strict=True):
            ordered[position] = part
    return tuple(ordered)


def merged_title(line):
    """The text of a header row whose cells all repeat one merged title, or None."""
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    is_repeated = len(cells) > 1 and len(set(cells)) == 1
    has_letters = any(character.isalpha() for character in cells[0])      # "| 0 | 0 |" holds values, not a title
    if is_repeated and has_letters:
        return cells[0]
    return None


def compact_tables(text):
    """The same markdown tables in fewer tokens: reading the prompt is most of the answer time."""
    compacted = []
    table_line = 0          # 1 on the header row, 2 on its separator, 0 outside a table
    for line in text.split("\n"):
        table_line = table_line + 1 if line.startswith("|") else 0
        if table_line == SEPARATOR_POSITION and SEPARATOR_LINE.match(line):
            title = merged_title(compacted[-1])
            if title:
                compacted[-1] = f"| {title} |"
            line = LONG_DASHES.sub("---", line)
        compacted.append(line)
    return "\n".join(compacted)
