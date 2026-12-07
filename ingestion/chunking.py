"""Group parsed elements into chunks along the document's headings."""
from ingestion.models import Chunk

MAX_CHUNK_CHARS = 1800
PART_SEPARATOR = "\n\n"
PATH_SEPARATOR = " > "
TABLE_HEADER_LINES = 2          # header row and the |---| line of a markdown table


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


def fits_in_last_group(groups, element, max_chars):
    if not groups:
        return False
    last_group = groups[-1]
    last_element = last_group[0][0]
    if last_element.kind == "table":
        return False
    if last_element.heading_path != element.heading_path:
        return False
    texts = [text for _element, text in last_group]
    grown_length = len(PART_SEPARATOR.join(texts + [element.text]))
    return grown_length <= max_chars


def element_groups(elements, max_chars):
    """Lists of (element, text); each list becomes one chunk."""
    groups = []
    for element in elements:
        if element.kind == "heading":
            continue                    # its title is already in the heading_path of what follows
        if element.kind == "table":
            for part in table_parts(element.text, max_chars):
                groups.append([(element, part)])
            continue
        if fits_in_last_group(groups, element, max_chars):
            groups[-1].append((element, element.text))
        else:
            groups.append([(element, element.text)])
    return groups


def build_chunk(document, index, group):
    elements = [element for element, _text in group]
    texts = [text for _element, text in group]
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
    )


def chunk_document(document, max_chars=MAX_CHUNK_CHARS):
    groups = element_groups(document.elements, max_chars)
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
