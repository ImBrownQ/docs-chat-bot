"""Hand-written PDFs for tests, so that no test needs a PDF authoring library."""
from pathlib import Path

PAGE_WIDTH = 595
PAGE_HEIGHT = 200
FONT_SIZE = 18
MARGIN = 40
FIRST_PAGE_OBJECT = 4


def content_stream(text, gray, background, drawing):
    """`gray` and `background` are gray levels from 0 (black) to 1 (white); no background is white."""
    parts = []
    if background is not None:
        parts.append(f"{background} g 0 0 {PAGE_WIDTH} {PAGE_HEIGHT} re f")
    if drawing:
        parts.append(drawing)
    if text:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        parts.append(f"{gray} g BT /F1 {FONT_SIZE} Tf {MARGIN} {PAGE_HEIGHT // 2} Td ({escaped}) Tj ET")
    return " ".join(parts)


def pdf_objects(page_texts, gray, background, drawing):
    page_ids = [FIRST_PAGE_OBJECT + 2 * index for index in range(len(page_texts))]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Count {len(page_texts)} /Kids [{kids}] >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for page_id, text in zip(page_ids, page_texts, strict=True):
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>")
        stream = content_stream(text, gray, background, drawing)
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    return objects


def write_tiny_pdf(path, page_texts, gray=0.0, background=None, drawing=""):
    """One page per string, ASCII only; an empty string gives a blank page.
    `drawing` is raw PDF painting operators added to every page, under the text."""
    data = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(pdf_objects(page_texts, gray, background, drawing), start=1):
        offsets.append(len(data))
        data += f"{number} 0 obj\n{body}\nendobj\n".encode("ascii")
    xref_offset = len(data)
    entries = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    size = len(offsets) + 1
    data += (f"xref\n0 {size}\n0000000000 65535 f \n{entries}"
             f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n").encode("ascii")
    Path(path).write_bytes(data)
