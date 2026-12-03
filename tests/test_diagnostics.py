import logging
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from docling_core.types.doc import DocItemLabel, DoclingDocument, ProvenanceItem, BoundingBox, Size

from ingestion.documents.parser import parse_document
from tests.tiny_docx import write_tiny_docx

DOCLING_FILE = "/site-packages/docling_ibm_models/post_processor.py"


def log_from(pathname, message):
    logger = logging.getLogger("PostProcessorUnderTest")
    record = logger.makeRecord(logger.name, logging.WARNING, pathname, 1, message, (), None)
    logger.handle(record)


class LoggingConverter:
    def __init__(self, document=None, status="success", errors=()):
        self.document = document if document is not None else DoclingDocument(name="x")
        self.status = status
        self.errors = list(errors)

    def convert(self, path):
        log_from(DOCLING_FILE, "6 of 8 cells were dropped")
        log_from("/site-packages/other/module.py", "unrelated")
        return SimpleNamespace(document=self.document, status=self.status, errors=self.errors)


class TestConversionDiagnostics(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "a.docx")
        write_tiny_docx(self.path, ["x"])

    def warnings_for(self, converter):
        return " | ".join(parse_document(self.path, converter).warnings)

    def test_docling_log_warnings_reach_the_result(self):
        warnings = self.warnings_for(LoggingConverter())
        self.assertIn("6 of 8 cells were dropped", warnings)
        self.assertNotIn("unrelated", warnings)

    def test_partial_success_is_reported(self):
        error = SimpleNamespace(error_message="page 3 failed")
        warnings = self.warnings_for(LoggingConverter(status="partial_success", errors=[error]))
        self.assertIn("partial_success", warnings)
        self.assertIn("page 3 failed", warnings)

    def test_garbled_text_is_reported(self):
        document = DoclingDocument(name="x")
        document.add_page(page_no=1, size=Size(width=100, height=100))
        box = BoundingBox(l=0, t=0, r=1, b=1)
        document.add_text(label=DocItemLabel.TEXT, text="\ue041\ue042\ue043",
                          prov=ProvenanceItem(page_no=1, bbox=box, charspan=(0, 3)))
        result = parse_document(self.path, LoggingConverter(document))
        self.assertEqual(result.empty_pages, [1])
        self.assertTrue(any("garbled" in warning for warning in result.warnings))


if __name__ == "__main__":
    unittest.main()
