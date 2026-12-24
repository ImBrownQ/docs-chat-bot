"""Group parsed elements into chunks along the document's headings."""
import re
from dataclasses import dataclass, field

from ingestion.models import Chunk

MAX_CHUNK_CHARS = 1800
PART_SEPARATOR = "\n\n"
PATH_SEPARATOR = " > "
TABLE_HEADER_LINES = 2          # header row and the |---| line of a markdown table
DATA_START_CHARS = "+-("         # a value cell starts with a digit or a sign
YEAR_LABEL = re.compile(r"^(?:19|20)\d{2}$")


@dataclass
class ChunkGroup:
    entries: list = field(default_factory=list)     # (element, text)
    table_id: str | None = None
    table_part: int | None = None


def table_parts(text, max_chars):
    """Split a long markdown table by rows; every part repeats the header so its columns stay named."""
    if len(text) <= max_chars:
        return [text]
    lines = text.splitlines()
    header = lines[:TABLE_HEADER_LINES]
    parts = []
    current = list(header)
    for row in lines[TABLE_HEADER_LINES:]:
        grown_length = len("\n".join(current + [row]))
        has_rows = len(current) > TABLE_HEADER_LINES
        if grown_length > max_chars and has_rows:
            parts.append("\n".join(current))
            current = list(header)
        current.append(row)
    parts.append("\n".join(current))
    return parts


def table_header(text):
    """The header cells of a markdown table, or None when it has no rows."""
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|") or set(line.replace("|", "").strip()) <= {"-", ":", " "}:
            continue
        cells = tuple(cell.replace("*", "").strip() for cell in line.strip("|").split("|"))
        if len(cells) > 1 and len(set(cells)) == 1:        # a merged title row, not the header
            continue
        return cells
    return None


def looks_like_data(header):
    """Whether the first row of a table reads as values, not as column names.
    A column name that is just a year (2025, 2026) is a label, not a data value."""
    for cell in header[1:]:
        if not cell:
            continue
        starts_as_data = cell[0].isdigit() or cell[0] in DATA_START_CHARS
        if starts_as_data and not YEAR_LABEL.match(cell.strip()):
            return True
    return False


def continues_table(active, element, header):
    """Whether a table element is a new part of the active logical table."""
    if active is None or header is None or active["header"] is None:
        return False
    if element.heading_path != active["heading_path"]:
        return False
    if header == active["header"]:
        return True
    if len(header) != len(active["header"]):
        return False
    adjacent_pages = (element.page is not None and active["page"] is not None
                      and element.page == active["page"] + 1)
    return adjacent_pages and looks_like_data(header)


def table_state(active, element, header, source, number, continued):
    """The active table state after adding this element, starting a new table when needed."""
    if continued:
        active["page"] = element.page
        return active
    table_id = f"{source}#table-{number}"
    return {"id": table_id, "header": header, "heading_path": element.heading_path,
            "page": element.page, "parts": 0}


def fits_in_last_group(groups, element, max_chars):
    if not groups:
        return False
    last_group = groups[-1]
    if last_group.table_id is not None:
        return False
    last_element = last_group.entries[0][0]
    if last_element.kind == "table":
        return False
    if last_element.heading_path != element.heading_path:
        return False
    texts = [text for _element, text in last_group.entries]
    grown_length = len(PART_SEPARATOR.join(texts + [element.text]))
    return grown_length <= max_chars


def element_groups(elements, max_chars, source=""):
    """Chunk groups with the logical table identity of table chunks."""
    groups = []
    active_table = None
    table_number = 0
    for element in elements:
        if element.kind == "heading":
            active_table = None
            continue                    # its title is already in the heading_path of what follows
        if element.kind == "table":
            header = table_header(element.text)
            continued = continues_table(active_table, element, header)
            if not continued:
                table_number += 1
            active_table = table_state(active_table, element, header, source, table_number, continued)
            for part in table_parts(element.text, max_chars):
                table_part = active_table["parts"]
                active_table["parts"] += 1
                groups.append(ChunkGroup([(element, part)], active_table["id"], table_part))
            continue
        active_table = None
        if fits_in_last_group(groups, element, max_chars):
            groups[-1].entries.append((element, element.text))
        else:
            groups.append(ChunkGroup([(element, element.text)]))
    return groups


def build_chunk(document, index, group):
    elements = [element for element, _text in group.entries]
    texts = [text for _element, text in group.entries]
    pages = {element.page for element in elements if element.page is not None}
    kinds = [element.kind for element in elements]
    return Chunk(
        chunk_id=f"{document.source}#{index}",
        source=document.source,
        title=document.title,
        heading_path=elements[0].heading_path,
        text=PART_SEPARATOR.join(texts),
        pages=tuple(sorted(pages)),
        element_kinds=tuple(dict.fromkeys(kinds)),
        table_id=group.table_id,
        table_part=group.table_part,
    )


def chunk_document(document, max_chars=MAX_CHUNK_CHARS):
    groups = element_groups(document.elements, max_chars, document.source)
    chunks = []
    for index, group in enumerate(groups):
        chunks.append(build_chunk(document, index, group))
    return chunks


def context_path(chunk):
    """Document title, then the headings; PDF headings do not start with the title, DOCX ones do."""
    path = chunk.heading_path
    if not path or path[0] != chunk.title:
        path = (chunk.title,) + path
    return PATH_SEPARATOR.join(path)


def embedding_text(chunk):
    return context_path(chunk) + "\n" + chunk.text
