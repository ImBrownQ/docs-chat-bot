"""Docling configuration. Imported only inside the bench environment (see library_worker)."""
import os

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (EasyOcrOptions, OcrMacOptions, PdfPipelineOptions,
                                                RapidOcrOptions, TesseractCliOcrOptions)
from docling.document_converter import DocumentConverter, PdfFormatOption

TESSDATA_DIRECTORY = os.path.abspath(".venvs/tessdata")   # eng, osd and vie (tessdata_best)

# The default OCR settings do not include Vietnamese, so both engines set it explicitly.
OCR_OPTIONS = {
    "ocrmac": OcrMacOptions(lang=["vi-VT", "en-US"]),      # Apple Vision, macOS only
    "easyocr": EasyOcrOptions(lang=["vi", "en"]),
    "tesseract": TesseractCliOcrOptions(lang=["vie", "eng"], path=TESSDATA_DIRECTORY),
    "tesseract-fullpage": TesseractCliOcrOptions(lang=["vie", "eng"], path=TESSDATA_DIRECTORY,
                                                 force_full_page_ocr=True),
    "rapidocr-v6": RapidOcrOptions(lang=["vi"]),            # resolves to PP-OCRv6
    "rapidocr-latin": RapidOcrOptions(lang=["latin"]),      # resolves to PP-OCRv5 latin
}


def build_converter(ocr_engine):
    """ocr_engine: a key of OCR_OPTIONS, or None to read the text layer only."""
    options = PdfPipelineOptions()
    if ocr_engine is not None and ocr_engine.startswith("tesseract"):
        os.environ["TESSDATA_PREFIX"] = TESSDATA_DIRECTORY     # Docling lists languages without the path option
    options.do_ocr = ocr_engine is not None
    if ocr_engine is not None:
        options.ocr_options = OCR_OPTIONS[ocr_engine]
    pdf_option = PdfFormatOption(pipeline_options=options)
    return DocumentConverter(format_options={InputFormat.PDF: pdf_option})
