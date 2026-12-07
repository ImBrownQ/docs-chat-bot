"""Turn a Docling document into a flat list of Elements in reading order."""
from docling_core.types.doc import DocItemLabel, ImageRefMode, PictureItem, TableItem
from docling_core.types.doc.common.content_layer import ContentLayer

from ingestion.models import Element
from ingestion.text_cleaning import clean_text

# Headers and footers ("furniture") are left out; speaker notes are content.
CONTENT_LAYERS = {ContentLayer.BODY, ContentLayer.NOTES}
HEADING_LABELS = (DocItemLabel.TITLE, DocItemLabel.SECTION_HEADER)
TITLE_LEVEL = 0


def element_kind(item):
    if item.label in HEADING_LABELS:
        return "heading"
    if item.label == DocItemLabel.LIST_ITEM:
        return "list"
    if isinstance(item, TableItem):
        return "table"
    if isinstance(item, PictureItem):
        return "table"                  # only pictures carrying chart data have any text
    return "paragraph"


def has_chart_data(item):
    return item.meta is not None and item.meta.tabular_chart is not None


def clean_table(markdown):
    """Same normalization as running text, keeping one line per row."""
    lines = [clean_text(line) for line in markdown.splitlines()]
    return "\n".join(line for line in lines if line)


def exported_captions(document):
    """References of captions already written out with their table or chart."""
    owners = list(document.tables)
    for picture in document.pictures:
        if has_chart_data(picture):
            owners.append(picture)
    references = set()
    for owner in owners:
        for caption in owner.captions:
            references.add(caption.cref)
    return references


def inside_table(item, document):
    """Formatted DOCX cells also hang under their table; the table markdown already has their text."""
    parent_reference = item.parent
    while parent_reference is not None:
        parent = parent_reference.resolve(document)
        if isinstance(parent, TableItem):
            return True
        parent_reference = parent.parent
    return False


def element_text(item, document):
    if isinstance(item, TableItem):
        return clean_table(item.export_to_markdown(document))
    if isinstance(item, PictureItem):
        if not has_chart_data(item):
            return ""
        markdown = item.export_to_markdown(document, image_mode=ImageRefMode.PLACEHOLDER, image_placeholder="")
        return clean_table(markdown)
    return clean_text(getattr(item, "text", ""))


def heading_level(item):
    if item.label == DocItemLabel.TITLE:
        return TITLE_LEVEL
    return item.level


def location(item, document):
    """(page number, top-left bbox), or (None, None) for formats without positions."""
    if not item.prov:
        return None, None
    provenance = item.prov[0]
    page = document.pages.get(provenance.page_no)
    if page is None:
        return provenance.page_no, None
    box = provenance.bbox.to_top_left_origin(page.size.height)
    return provenance.page_no, (box.l, box.t, box.r, box.b)


def elements_from_document(document, source):
    elements = []
    open_headings = []                  # (level, title) of the sections we are inside
    skipped = exported_captions(document)
    items = document.iterate_items(traverse_pictures=True, included_content_layers=CONTENT_LAYERS)
    for item, _depth in items:
        if item.self_ref in skipped or inside_table(item, document):
            continue
        text = element_text(item, document)
        if not text:
            continue
        kind = element_kind(item)
        if kind == "heading":
            level = heading_level(item)
            while open_headings and open_headings[-1][0] >= level:
                open_headings.pop()
        heading_path = tuple(title for _level, title in open_headings)
        page, bbox = location(item, document)
        elements.append(Element(source, page, kind, text, heading_path, bbox))
        if kind == "heading":
            open_headings.append((level, text))
    return elements
