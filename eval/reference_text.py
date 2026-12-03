"""Raw text of a source file, read without any of our parsers, to check gold evidence against."""
import os
import re
import zipfile
from xml.etree import ElementTree

import pypdfium2

DOCX_PARTS = re.compile(r"word/(document|header\d*|footer\d*|footnotes)\.xml")
PPTX_TEXT_PARTS = re.compile(r"ppt/(slides/slide\d+|notesSlides/notesSlide\d+)\.xml")
PPTX_CHART_PARTS = re.compile(r"ppt/.*charts/chart\d+\.xml")
XLSX_SHEET_PARTS = re.compile(r"xl/worksheets/sheet\d+\.xml")
XLSX_SHARED_STRINGS = "xl/sharedStrings.xml"


class UnsupportedFormatError(Exception):
    pass


def local_name(element):
    return element.tag.rsplit("}", 1)[-1]


def elements_named(root, name):
    for element in root.iter():
        if local_name(element) == name:
            yield element


def joined_text(element):
    return "".join(node.text or "" for node in elements_named(element, "t"))


def matching_parts(archive, pattern):
    return sorted(name for name in archive.namelist() if pattern.fullmatch(name))


def read_xml(archive, part_name):
    return ElementTree.fromstring(archive.read(part_name))


def paragraph_lines(archive, pattern):
    lines = []
    for part_name in matching_parts(archive, pattern):
        for paragraph in elements_named(read_xml(archive, part_name), "p"):
            lines.append(joined_text(paragraph))
    return lines


def docx_text(path):
    with zipfile.ZipFile(path) as archive:
        return "\n".join(paragraph_lines(archive, DOCX_PARTS))


def pptx_text(path):
    with zipfile.ZipFile(path) as archive:
        lines = paragraph_lines(archive, PPTX_TEXT_PARTS)
        for part_name in matching_parts(archive, PPTX_CHART_PARTS):
            for value in elements_named(read_xml(archive, part_name), "v"):
                lines.append(value.text or "")
    return "\n".join(lines)


def read_shared_strings(archive):
    if XLSX_SHARED_STRINGS not in archive.namelist():
        return []
    root = read_xml(archive, XLSX_SHARED_STRINGS)
    return [joined_text(item) for item in elements_named(root, "si")]


def cell_text(cell, shared_strings):
    cell_type = cell.get("t")
    if cell_type == "inlineStr":
        return joined_text(cell)
    values = [node.text or "" for node in elements_named(cell, "v")]
    if not values:
        return ""
    if cell_type == "s":
        return shared_strings[int(values[0])]
    return values[0]


def row_text(row, shared_strings):
    cells = []
    for cell in elements_named(row, "c"):
        text = cell_text(cell, shared_strings)
        if text:
            cells.append(text)
    return " ".join(cells)


def xlsx_text(path):
    lines = []
    with zipfile.ZipFile(path) as archive:
        shared_strings = read_shared_strings(archive)
        for part_name in matching_parts(archive, XLSX_SHEET_PARTS):
            for row in elements_named(read_xml(archive, part_name), "row"):
                lines.append(row_text(row, shared_strings))
    return "\n".join(lines)


def pdf_text(path):
    document = pypdfium2.PdfDocument(path)
    try:
        page_texts = [page.get_textpage().get_text_range() for page in document]
    finally:
        document.close()
    return "\n".join(page_texts)


EXTRACTORS = {".pdf": pdf_text, ".docx": docx_text, ".pptx": pptx_text, ".xlsx": xlsx_text}


def reference_text(path):
    suffix = os.path.splitext(path)[1].lower()
    extractor = EXTRACTORS.get(suffix)
    if extractor is None:
        raise UnsupportedFormatError(f"no reference extractor for {path}")
    return extractor(path)
