"""Find pages whose content was lost or unreadable, so that loss is never silent."""
import pypdfium2
from PIL import ImageChops, ImageFilter

from ingestion.text_cleaning import is_garbled

INK_CONTRAST = 40               # a pixel this far from its surroundings, either way, counts as ink
MARGIN_RATIO = 0.05             # scanner edges and shadows live in the outer 5% of each side
BACKGROUND_BLUR = 20            # pixels; wider than any text stroke, narrower than uneven lighting
MIN_INK_RATIO = 0.001           # share of ink pixels above which a page is not blank


def pdf_page_numbers(path):
    document = pypdfium2.PdfDocument(path)
    try:
        return list(range(1, len(document) + 1))
    finally:
        document.close()


def inner_area(image):
    margin_x = int(image.width * MARGIN_RATIO)
    margin_y = int(image.height * MARGIN_RATIO)
    return image.crop((margin_x, margin_y, image.width - margin_x, image.height - margin_y))


def ink_ratio(page):
    """Share of pixels that stand out from their local background, so lighting gradients do not count."""
    image = inner_area(page.render(grayscale=True).to_pil().convert("L"))
    background = image.filter(ImageFilter.BoxBlur(BACKGROUND_BLUR))
    contrast = ImageChops.difference(image, background)
    levels = contrast.histogram()
    ink = sum(levels[INK_CONTRAST + 1:])
    return ink / (image.width * image.height)


def nonblank_pages(path, page_numbers):
    """Which of the given 1-based pages have visible content. Only those pages are rendered."""
    document = pypdfium2.PdfDocument(path)
    try:
        found = []
        for number in page_numbers:
            if ink_ratio(document[number - 1]) > MIN_INK_RATIO:
                found.append(number)
        return found
    finally:
        document.close()


def pages_without_text(candidate_pages, elements):
    pages_with_text = {element.page for element in elements}
    return [page for page in candidate_pages if page not in pages_with_text]


def garbled_pages(elements):
    """Pages (None for formats without pages) whose text came out of a broken font mapping."""
    texts_by_page = {}
    for element in elements:
        texts_by_page.setdefault(element.page, []).append(element.text)
    return [page for page, texts in texts_by_page.items() if is_garbled(" ".join(texts))]

