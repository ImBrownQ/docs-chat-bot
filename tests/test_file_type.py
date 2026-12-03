import tempfile
import unittest
from pathlib import Path

from ingestion.documents.file_type import OLE_SIGNATURE, check_content, content_type
from ingestion.models import ParseError
from tests.tiny_docx import write_tiny_docx
from tests.tiny_pdf import write_tiny_pdf


class TestFileType(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def raw(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return str(path)

    def pdf(self, name):
        path = str(self.folder / name)
        write_tiny_pdf(path, ["Hoa don"])
        return path

    def test_pdf(self):
        self.assertEqual(content_type(self.pdf("a.pdf")), "pdf")

    def test_pdf_after_junk(self):
        data = Path(self.pdf("a.pdf")).read_bytes()
        self.assertEqual(content_type(self.raw("b.pdf", b"junk\n" + data)), "pdf")

    def test_office_zip(self):
        path = str(self.folder / "a.docx")
        write_tiny_docx(path, ["x"])
        self.assertEqual(content_type(path), "office")

    def test_protected_office(self):
        self.assertEqual(content_type(self.raw("a.xlsx", OLE_SIGNATURE + b"rest")), "protected-office")

    def test_unknown(self):
        self.assertEqual(content_type(self.raw("a.pdf", b"hello")), "unknown")
        self.assertEqual(content_type(self.raw("b.pdf", b"")), "unknown")

    def test_pdf_named_docx_is_rejected(self):
        with self.assertRaisesRegex(ParseError, "a.docx.*PDF"):
            check_content(self.pdf("a.docx"))

    def test_protected_office_message(self):
        with self.assertRaisesRegex(ParseError, "a.xlsx.*password"):
            check_content(self.raw("a.xlsx", OLE_SIGNATURE + b"rest"))

    def test_unreadable_file_is_a_parse_error(self):
        path = self.pdf("locked.pdf")
        Path(path).chmod(0)
        self.addCleanup(Path(path).chmod, 0o600)
        with self.assertRaisesRegex(ParseError, "locked.pdf"):
            check_content(path)

    def test_matching_files_pass(self):
        check_content(self.pdf("a.pdf"))
        path = str(self.folder / "a.pptx")
        write_tiny_docx(path, ["x"])
        check_content(path)


if __name__ == "__main__":
    unittest.main()
