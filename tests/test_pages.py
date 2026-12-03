import tempfile
import unittest
from pathlib import Path

from ingestion.documents.pages import nonblank_pages, pages_without_text, pdf_page_numbers
from ingestion.documents.parser import parse_document
from ingestion.models import Element
from tests.test_document_parser import FakeConverter
from tests.tiny_docx import write_tiny_docx
from tests.tiny_pdf import write_tiny_pdf


class TestPages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def pdf(self, page_texts, name="a.pdf"):
        path = str(self.folder / name)
        write_tiny_pdf(path, page_texts)
        return path

    def test_page_numbers(self):
        self.assertEqual(pdf_page_numbers(self.pdf(["Hoa don", ""])), [1, 2])

    def test_nonblank_pages_looks_only_at_the_given_pages(self):
        path = self.pdf(["Hoa don", ""])
        self.assertEqual(nonblank_pages(path, [1, 2]), [1])
        self.assertEqual(nonblank_pages(path, [2]), [])

    def test_light_gray_text_is_not_blank(self):
        path = str(self.folder / "gray.pdf")
        write_tiny_pdf(path, ["Hoa don dich vu thang 11"], gray=0.79)
        self.assertEqual(nonblank_pages(path, [1]), [1])

    def test_gray_background_blank_page_is_blank(self):
        path = str(self.folder / "background.pdf")
        write_tiny_pdf(path, [""], background=0.8)
        self.assertEqual(nonblank_pages(path, [1]), [])

    def test_text_on_gray_background(self):
        path = str(self.folder / "text_on_background.pdf")
        write_tiny_pdf(path, ["Hoa don"], background=0.8)
        self.assertEqual(nonblank_pages(path, [1]), [1])

    def test_light_text_on_dark_page_is_not_blank(self):
        path = str(self.folder / "dark.pdf")
        write_tiny_pdf(path, ["Hoa don dich vu thang 11"], gray=1.0, background=0.1)
        self.assertEqual(nonblank_pages(path, [1]), [1])

    def test_dark_blank_page_is_blank(self):
        path = str(self.folder / "dark_blank.pdf")
        write_tiny_pdf(path, [""], background=0.1)
        self.assertEqual(nonblank_pages(path, [1]), [])

    def blank_scan(self, drawing):
        path = str(self.folder / "scan.pdf")
        write_tiny_pdf(path, [""], background=0.9, drawing=drawing)
        return nonblank_pages(path, [1])

    def test_blank_scan_with_dark_edge_is_blank(self):
        self.assertEqual(self.blank_scan("0.2 g 0 0 12 200 re f"), [])

    def test_blank_scan_with_specks_is_blank(self):
        specks = " ".join(f"0 g {x} {y} 1 1 re f" for x, y in ((100, 50), (300, 120), (450, 80), (200, 160)))
        self.assertEqual(self.blank_scan(specks), [])

    def test_blank_scan_with_uneven_light_is_blank(self):
        # brightness falling from 0.94 to 0.67 across the page, as under a desk lamp
        bands = " ".join(f"{0.94 - 0.03 * step:.2f} g {step * 60} 0 60 200 re f" for step in range(10))
        self.assertEqual(self.blank_scan(bands), [])

    def test_text_on_uneven_scan_is_not_blank(self):
        path = str(self.folder / "scan_text.pdf")
        bands = " ".join(f"{0.94 - 0.03 * step:.2f} g {step * 60} 0 60 200 re f" for step in range(10))
        write_tiny_pdf(path, ["Hoa don dich vu thang 11"], drawing=bands)
        self.assertEqual(nonblank_pages(path, [1]), [1])

    def test_pages_without_text(self):
        element = Element("a.pdf", 1, "paragraph", "a", (), None)
        self.assertEqual(pages_without_text([1, 2], [element]), [2])

    def test_lost_page_is_reported_even_if_the_converter_dropped_it(self):
        result = parse_document(self.pdf(["Hoa don"]), FakeConverter())
        self.assertEqual((result.empty_pages, result.page_count), ([1], 1))
        self.assertTrue(any("1" in warning for warning in result.warnings))

    def test_blank_page_is_not_reported(self):
        self.assertEqual(parse_document(self.pdf([""]), FakeConverter()).empty_pages, [])

    def test_office_files_are_not_rendered(self):
        path = str(self.folder / "a.docx")
        write_tiny_docx(path, ["x"])
        self.assertEqual(parse_document(path, FakeConverter()).empty_pages, [])


if __name__ == "__main__":
    unittest.main()
