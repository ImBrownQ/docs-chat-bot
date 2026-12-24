"""Label a chunk for people and for the prompt; read back the [n] numbers the model cited."""
import re
from pathlib import Path

LABEL_SEPARATOR = " · "
HEADING_SEPARATOR = " > "
PAGE_RANGE_DASH = "–"
CITATION_PATTERN = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def page_text(pages):
    """(3,) → trang 3; (3, 4, 5) → trang 3–5; pages with a gap are listed: (3, 5) → trang 3, 5."""
    first = pages[0]
    last = pages[-1]
    if len(pages) == 1:
        return f"trang {first}"
    is_contiguous = last - first == len(pages) - 1
    if is_contiguous:
        return f"trang {first}{PAGE_RANGE_DASH}{last}"
    page_list = ", ".join(str(page) for page in pages)
    return f"trang {page_list}"


def source_label(chunk):
    parts = [Path(chunk.source).name]
    if chunk.pages:
        parts.append(page_text(chunk.pages))
    if chunk.heading_path:
        parts.append(HEADING_SEPARATOR.join(chunk.heading_path))
    return LABEL_SEPARATOR.join(parts)


def cited_numbers(text):
    """Every [n] and [n, m] in order of appearance, each number once."""
    numbers = []
    for group in CITATION_PATTERN.findall(text):
        for part in group.split(","):
            number = int(part)
            if number not in numbers:
                numbers.append(number)
    return numbers


def cited_chunks(text, chunks):
    """Keeps the model's own numbers, so [3] in the answer matches [3] in the source list;
    drops numbers with no chunk."""
    citations = []
    for number in cited_numbers(text):
        if 1 <= number <= len(chunks):
            citations.append((number, chunks[number - 1]))
    return citations


def excerpt(text, max_chars):
    """The start of a chunk on one line, for a short preview under its source."""
    one_line = " ".join(text.split())
    return one_line[:max_chars].strip()


def source_ref(number, pages):
    """The short source reference of a report cell: [1] trang 3, or just [1] without page numbers."""
    if pages:
        return f"[{number}] {page_text(pages)}"
    return f"[{number}]"
