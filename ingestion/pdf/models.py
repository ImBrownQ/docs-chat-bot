from dataclasses import dataclass, field

import pymupdf


class PdfParseError(Exception):
    """File cannot be opened or decrypted. The message always contains the path."""


@dataclass(frozen=True)
class Element:
    source: str
    page: int                   # 1-based
    kind: str                   # heading | paragraph | list | table | figure
    text: str
    heading_path: tuple         # titles of the sections enclosing this element
    bbox: tuple                 # (x0, y0, x1, y1) in visual (rotated) page space


@dataclass
class ParsedPdf:
    source: str
    title: str
    page_count: int
    elements: list = field(default_factory=list)
    needs_ocr_pages: list = field(default_factory=list)   # 1-based pages without a usable text layer
    warnings: list = field(default_factory=list)


@dataclass
class TextLine:
    raw_rect: pymupdf.Rect
    visual_rect: pymupdf.Rect
    text: str
    font_size: float
    block_index: int
    is_bold: bool = False
    lines_in_block: int = 1


@dataclass
class LayoutItem:
    kind: str                   # heading | paragraph | bullet | table | figure
    text: str
    visual_rect: pymupdf.Rect
    level: int = 0


@dataclass
class PageGeometry:
    number: int                 # 1-based
    width: float
    height: float
    has_images: bool


@dataclass
class PageContent:
    geometry: PageGeometry
    lines: list
    table_items: list
    figure_items: list
    raw_text: str
