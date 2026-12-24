"""The intermediate representation shared by parsing and chunking, whatever the file format."""
from dataclasses import dataclass, field


class ParseError(Exception):
    """A document could not be parsed. The message always says what to look at."""


@dataclass(frozen=True)
class Element:
    source: str
    page: int | None            # 1-based page, slide or sheet; None when the format has no pages
    kind: str                   # heading | paragraph | list | table
    text: str                   # tables are markdown
    heading_path: tuple         # titles of the sections enclosing this element
    bbox: tuple | None          # (left, top, right, bottom), origin at the top left of the page


@dataclass
class ParsedDocument:
    source: str
    title: str
    page_count: int
    elements: list = field(default_factory=list)
    empty_pages: list = field(default_factory=list)       # pages whose content was lost or is garbled
    warnings: list = field(default_factory=list)


@dataclass(frozen=True)
class Chunk:
    chunk_id: str               # "<source>#<index>", index counted from 0 within the document
    source: str
    title: str
    heading_path: tuple
    text: str
    pages: tuple                # sorted, unique, without None; empty for formats without pages
    element_kinds: tuple        # kinds of the grouped elements, in order of first appearance
    table_id: str | None = None     # logical table the chunk belongs to; None outside tables
    table_part: int | None = None   # 0-based part of that table, in reading order
