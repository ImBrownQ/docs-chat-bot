import tempfile
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace

from docling.document_converter import DocumentConverter
from docling_core.types.doc import DoclingDocument

from ingestion.documents.parser import parse_document
from ingestion.models import ParseError
from tests.tiny_docx import write_tiny_docx
from tests.tiny_pdf import write_tiny_pdf


class FakeConverter:
    def __init__(self, document=None, failure=None):
        self.document = document if document is not None else DoclingDocument(name="x")
        self.failure = failure

    def convert(self, path):
        if self.failure:
            raise self.failure
        return SimpleNamespace(document=self.document)


def titled_document():
    document = DoclingDocument(name="x")
    document.add_page(page_no=1, size={"width": 100, "height": 100})
    document.add_title("Tiêu đề")
    return document


class TestParseDocument(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def file(self, name):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        if path.suffix == ".pdf":
            write_tiny_pdf(str(path), ["Hoa don"])
        else:
            write_tiny_docx(str(path), ["x"])
        return str(path)

    def test_returns_ir(self):
        path = self.file("a.docx")
        result = parse_document(path, FakeConverter(titled_document()))
        self.assertEqual((result.source, result.title, result.page_count), (path, "Tiêu đề", 1))
        self.assertEqual([element.text for element in result.elements], ["Tiêu đề"])
        self.assertEqual(result.warnings, [])

    def test_title_falls_back_to_the_file_name(self):
        self.assertEqual(parse_document(self.file("báo cáo.docx"), FakeConverter()).title, "báo cáo")

    def test_unsupported_suffix(self):
        path = self.file("a.txt")
        with self.assertRaisesRegex(ParseError, "a.txt"):
            parse_document(path, FakeConverter())

    def test_missing_file(self):
        with self.assertRaisesRegex(ParseError, "khong_co.pdf"):
            parse_document(str(self.folder / "khong_co.pdf"), FakeConverter())

    def test_converter_failure_is_wrapped(self):
        path = self.file("a.pdf")
        with self.assertRaisesRegex(ParseError, "a.pdf.*password"):
            parse_document(path, FakeConverter(failure=RuntimeError("password")))

    def test_wrong_content_is_rejected_before_conversion(self):
        path = str(self.folder / "scan.docx")
        write_tiny_pdf(path, ["Hoa don"])
        with self.assertRaisesRegex(ParseError, "scan.docx.*PDF"):
            parse_document(path, FakeConverter(failure=AssertionError("converter must not run")))

    def parse_real_docx(self, folder_name, file_name):
        folder = self.folder / folder_name
        folder.mkdir()
        path = str(folder / file_name)
        write_tiny_docx(path, ["Báo cáo quý", "Doanh thu tăng"])
        return path, parse_document(path, DocumentConverter())   # DOCX needs no model or OCR

    def test_vietnamese_path_with_real_docling(self):
        path, result = self.parse_real_docx("thư mục có dấu", "báo cáo quý.docx")
        self.assertEqual(result.source, path)
        self.assertIn("Doanh thu tăng", [element.text for element in result.elements])

    def test_decomposed_vietnamese_path_with_real_docling(self):
        # macOS file names often come back decomposed (NFD)
        folder_name = unicodedata.normalize("NFD", "thư mục có dấu")
        file_name = unicodedata.normalize("NFD", "báo cáo quý.docx")
        path, result = self.parse_real_docx(folder_name, file_name)
        self.assertEqual(result.source, path)
        self.assertIn("Doanh thu tăng", [element.text for element in result.elements])

    def test_no_text_at_all_warns(self):
        self.assertTrue(parse_document(self.file("a.docx"), FakeConverter()).warnings)


if __name__ == "__main__":
    unittest.main()
