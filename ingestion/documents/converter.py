"""Docling converter configured for local Tesseract OCR in Vietnamese and English."""
import os
import subprocess
import tempfile
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from PIL import Image

from ingestion.models import ParseError

OCR_LANGUAGES = ("vie", "eng")
REQUIRED_DATA = OCR_LANGUAGES + ("osd",)     # osd turns sideways scans before reading them
LOAD_FAILURE = "Failed loading language"
TRIAL_IMAGE_SIZE = (200, 60)
INSTALL_HINT = ("macOS: brew install tesseract. Windows: install the UB Mannheim build and add it to PATH. "
                "Vietnamese needs vie.traineddata (tessdata_best) next to eng and osd; "
                "set TESSDATA_PREFIX to its folder.")


def run_tesseract(arguments, tessdata_directory, run):
    command = ["tesseract"] + arguments
    if tessdata_directory:
        command += ["--tessdata-dir", tessdata_directory]
    try:
        return run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as failure:
        raise ParseError(f"Tesseract command not found. {INSTALL_HINT}") from failure


def check_data_is_listed(tessdata_directory, run):
    completed = run_tesseract(["--list-langs"], tessdata_directory, run)
    installed = (completed.stdout + "\n" + completed.stderr).split()
    missing = [name for name in REQUIRED_DATA if name not in installed]
    if missing:
        raise ParseError(f"Tesseract language data missing: {', '.join(missing)}. {INSTALL_HINT}")


def check_languages_load(tessdata_directory, run):
    """A damaged file is still listed, and Tesseract then reads with the other language only."""
    with tempfile.TemporaryDirectory() as folder:
        image_path = str(Path(folder) / "blank.png")
        Image.new("L", TRIAL_IMAGE_SIZE, "white").save(image_path)
        for language in OCR_LANGUAGES:
            completed = run_tesseract([image_path, "-", "-l", language], tessdata_directory, run)
            if completed.returncode != 0 or LOAD_FAILURE in completed.stderr:
                raise ParseError(f"Tesseract cannot load language data: {language}. {INSTALL_HINT}")


def check_tesseract(tessdata_directory, run=subprocess.run):
    """Fail loudly: without Tesseract or its language data, scanned pages would come out empty."""
    check_data_is_listed(tessdata_directory, run)
    check_languages_load(tessdata_directory, run)


def build_converter(tessdata_directory=None, check=check_tesseract):
    directory = tessdata_directory or os.environ.get("TESSDATA_PREFIX")
    check(directory)
    options = PdfPipelineOptions()
    options.ocr_options = TesseractCliOcrOptions(lang=list(OCR_LANGUAGES), path=directory)
    if directory:
        os.environ["TESSDATA_PREFIX"] = directory      # Docling lists languages without the path option
    pdf_option = PdfFormatOption(pipeline_options=options)
    return DocumentConverter(format_options={InputFormat.PDF: pdf_option})
