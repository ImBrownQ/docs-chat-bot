"""The parsers under comparison. Each one turns files into retrieval units."""
import functools
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass

from eval.markdown_units import split_markdown_blocks, strip_markdown
from ingestion.pdf.parser import parse_pdf

BENCH_PYTHON = ".venvs/bench/bin/python"        # see eval/bench_requirements.txt
PDF_ONLY = (".pdf",)
ALL_SUFFIXES = (".pdf", ".docx", ".pptx", ".xlsx")
ERROR_TAIL = 2000


@dataclass
class ParseOutput:
    units: list
    seconds: float
    error: str = ""


@dataclass(frozen=True)
class Parser:
    name: str
    suffixes: tuple
    parse_files: Callable               # list of paths -> {path: ParseOutput}


def cleaned_units(blocks):
    """The same normalization for every parser."""
    units = []
    for block in blocks:
        unit = strip_markdown(block).strip()
        if unit:
            units.append(unit)
    return units


def parse_own_file(path):
    started = time.perf_counter()
    try:
        elements = parse_pdf(path).elements
    except Exception as failure:        # recorded like a library failure
        return ParseOutput([], time.perf_counter() - started, str(failure))
    seconds = time.perf_counter() - started
    return ParseOutput(cleaned_units(element.text for element in elements), seconds)


def parse_own(paths):
    return {path: parse_own_file(path) for path in paths}


def to_output(record):
    units = cleaned_units(split_markdown_blocks(record["markdown"]))
    return ParseOutput(units, record["seconds"], record["error"])


def run_library(interpreter, library, paths):
    with tempfile.TemporaryDirectory() as folder:
        paths_file = os.path.join(folder, "paths.json")
        result_file = os.path.join(folder, "result.json")
        with open(paths_file, "w", encoding="utf-8") as file:
            json.dump(paths, file)
        command = [interpreter, "-W", "ignore", "-m", "eval.library_worker", library, paths_file, result_file]
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(f"{library} worker failed:\n{completed.stderr[-ERROR_TAIL:]}")
        with open(result_file, encoding="utf-8") as file:
            records = json.load(file)
    return {path: to_output(record) for path, record in records.items()}


def library_parser(name, interpreter, library, suffixes):
    return Parser(name, suffixes, functools.partial(run_library, interpreter, library))


OWN = Parser("own", PDF_ONLY, parse_own)
PYMUPDF4LLM = library_parser("pymupdf4llm", sys.executable, "pymupdf4llm", PDF_ONLY)
MARKITDOWN = library_parser("markitdown", BENCH_PYTHON, "markitdown", ALL_SUFFIXES)
DOCLING = library_parser("docling", BENCH_PYTHON, "docling", ALL_SUFFIXES)
DOCLING_OCRMAC = library_parser("docling-ocrmac", BENCH_PYTHON, "docling-ocrmac", ALL_SUFFIXES)
DOCLING_EASYOCR = library_parser("docling-easyocr", BENCH_PYTHON, "docling-easyocr", ALL_SUFFIXES)
DOCLING_TESSERACT = library_parser("docling-tesseract", BENCH_PYTHON, "docling-tesseract", PDF_ONLY)
DOCLING_TESSERACT_FULLPAGE = library_parser("docling-tesseract-fullpage", BENCH_PYTHON,
                                            "docling-tesseract-fullpage", PDF_ONLY)
DOCLING_RAPIDOCR_V6 = library_parser("docling-rapidocr-v6", BENCH_PYTHON, "docling-rapidocr-v6", PDF_ONLY)
DOCLING_RAPIDOCR_LATIN = library_parser("docling-rapidocr-latin", BENCH_PYTHON, "docling-rapidocr-latin",
                                        PDF_ONLY)


def isolated_parser(name, environment, suffixes):
    """A library with its own virtual environment .venvs/<environment>."""
    return library_parser(name, f".venvs/{environment}/bin/python", name, suffixes)


PADDLE_V5_LATIN = isolated_parser("paddle-v5-latin", "paddle", PDF_ONLY)
MARKER = isolated_parser("marker", "marker", ALL_SUFFIXES)
MINERU_BASIC = isolated_parser("mineru-basic", "mineru", ALL_SUFFIXES)
MINERU_STANDARD = isolated_parser("mineru-standard", "mineru", ALL_SUFFIXES)
UNSTRUCTURED = isolated_parser("unstructured", "unstructured", ALL_SUFFIXES)
LOCAL_PARSERS = (OWN, PYMUPDF4LLM)                       # run in the project environment
ALL_PARSERS = (OWN, PYMUPDF4LLM, MARKITDOWN, DOCLING, DOCLING_OCRMAC, DOCLING_EASYOCR,
               DOCLING_TESSERACT, DOCLING_RAPIDOCR_V6, DOCLING_RAPIDOCR_LATIN, PADDLE_V5_LATIN,
               DOCLING_TESSERACT_FULLPAGE,
               MARKER, MINERU_BASIC, MINERU_STANDARD, UNSTRUCTURED)
