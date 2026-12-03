"""Runs one third-party parser in its own process (and interpreter):
python -m eval.library_worker <library> <paths.json> <result.json>
Isolation matters: importing pymupdf4llm changes global pymupdf settings, and the other libraries
live in a separate virtual environment."""
import functools
import json
import os
import sys
import time

from eval.engine_loaders import MarkerConverter, MinerUConverter, PaddleConverter, UnstructuredConverter


def load_pymupdf4llm():
    import pymupdf4llm

    return pymupdf4llm.to_markdown


class MarkItDownConverter:
    def __init__(self):
        from markitdown import MarkItDown

        self.converter = MarkItDown(enable_plugins=False)    # no LLM or cloud service configured

    def __call__(self, path):
        return self.converter.convert(path).markdown


class DoclingConverter:
    def __init__(self, ocr_engine):
        from eval.docling_setup import build_converter

        self.converter = build_converter(ocr_engine)

    def __call__(self, path):
        return self.converter.convert(path).document.export_to_markdown()


def load_markitdown():
    return MarkItDownConverter()


LOADERS = {
    "pymupdf4llm": load_pymupdf4llm,
    "markitdown": load_markitdown,
    "docling": functools.partial(DoclingConverter, None),
    "docling-ocrmac": functools.partial(DoclingConverter, "ocrmac"),
    "docling-easyocr": functools.partial(DoclingConverter, "easyocr"),
    "docling-tesseract": functools.partial(DoclingConverter, "tesseract"),
    "docling-tesseract-fullpage": functools.partial(DoclingConverter, "tesseract-fullpage"),
    "docling-rapidocr-v6": functools.partial(DoclingConverter, "rapidocr-v6"),
    "docling-rapidocr-latin": functools.partial(DoclingConverter, "rapidocr-latin"),
    "paddle-v5-latin": functools.partial(PaddleConverter, lang="vi"),
    "marker": MarkerConverter,
    "mineru-basic": functools.partial(MinerUConverter, "basic"),
    "mineru-standard": functools.partial(MinerUConverter, "standard"),
    "unstructured": UnstructuredConverter,
}


def warm_up(convert, paths):
    """Convert one file of every format first, so model loading is not billed to a file."""
    seen_suffixes = set()
    for path in paths:
        suffix = os.path.splitext(path)[1]
        if suffix not in seen_suffixes:
            seen_suffixes.add(suffix)
            convert_one(convert, path)


def convert_one(convert, path):
    started = time.perf_counter()
    try:
        markdown = convert(path)
        error = ""
    except Exception as failure:    # one broken file must show up in the report, not stop the run
        markdown = ""
        error = f"{type(failure).__name__}: {failure}"
    return {"markdown": markdown, "seconds": time.perf_counter() - started, "error": error}


def main(library, paths_file, result_file):
    with open(paths_file, encoding="utf-8") as file:
        paths = json.load(file)
    convert = LOADERS[library]()
    warm_up(convert, paths)
    results = {}
    for path in paths:
        results[path] = convert_one(convert, path)
    with open(result_file, "w", encoding="utf-8") as file:
        json.dump(results, file, ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
