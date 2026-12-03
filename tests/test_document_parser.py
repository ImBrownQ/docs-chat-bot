import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from docling_core.types.doc import DoclingDocument

from ingestion.documents.parser import parse_document
from ingestion.models import ParseError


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
        path.write_bytes(b"x")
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

    def test_vietnamese_path(self):
        path = self.file("thư mục/báo cáo quý.docx")
        self.assertEqual(parse_document(path, FakeConverter(titled_document())).source, path)

    def test_no_text_at_all_warns(self):
        self.assertTrue(parse_document(self.file("a.docx"), FakeConverter()).warnings)


if __name__ == "__main__":
    unittest.main()
