"""Find pages whose content was lost or unreadable, so that loss is never silent."""
import pypdfium2

from ingestion.text_cleaning import is_garbled

INK_CONTRAST = 40               # a pixel this far from the page background, either way, counts as ink
MIN_INK_RATIO = 0.001           # share of ink pixels above which a page is not blank


def pdf_page_numbers(path):
    document = pypdfium2.PdfDocument(path)
    try:
        return list(range(1, len(document) + 1))
    finally:
        document.close()


def ink_ratio(page):
    image = page.render(grayscale=True).to_pil().convert("L")
    levels = image.histogram()
    background = levels.index(max(levels))          # the most common gray level
    darker = sum(levels[:max(background - INK_CONTRAST, 0)])
    lighter = sum(levels[background + INK_CONTRAST + 1:])
    return (darker + lighter) / (image.width * image.height)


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

