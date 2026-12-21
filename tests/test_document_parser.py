import tempfile
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace

from docling.document_converter import DocumentConverter
from openpyxl import Workbook
from docling_core.types.doc import DoclingDocument

from ingestion.documents.parser import document_title, parse_document
from ingestion.models import Element, ParseError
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


def element(kind, text, heading_path=()):
    return Element("a.pdf", 1, kind, text, heading_path, None)


class TestDocumentTitle(unittest.TestCase):
    def test_first_heading_with_content(self):
        elements = [element("heading", "Quy chế"), element("paragraph", "Điều 1", ("Quy chế",))]

        self.assertEqual(document_title(elements, "a.pdf"), "Quy chế")

    def test_stacked_headings_keep_the_first(self):
        # Docling gives every PDF section header level 1, so the first content sits only under "Điều 1".
        elements = [element("heading", "QUY CHẾ LÀM VIỆC"), element("heading", "CHƯƠNG I"),
                    element("heading", "Điều 1. Phạm vi"), element("paragraph", "Áp dụng…", ("Điều 1. Phạm vi",))]

        self.assertEqual(document_title(elements, "a.pdf"), "QUY CHẾ LÀM VIỆC")

    def test_headings_without_content_keep_the_first(self):
        elements = [element("heading", "Mở đầu"), element("heading", "Phụ lục")]

        self.assertEqual(document_title(elements, "a.pdf"), "Mở đầu")


def workbook(folder, name, rows, merged=None):
    book = Workbook()
    sheet = book.active
    for row in rows:
        sheet.append(row)
    if merged:
        sheet.merge_cells(merged)
    path = str(Path(folder) / name)
    book.save(path)
    return path


class TestSpreadsheetTitle(unittest.TestCase):
    """Real workbooks through Docling: the title comes from its structure, not from the markdown text."""
    @classmethod
    def setUpClass(cls):
        cls.converter = DocumentConverter()

    def title_of(self, name, rows, merged=None):
        folder = tempfile.mkdtemp()
        return parse_document(workbook(folder, name, rows, merged), self.converter).title

    def test_title_cell_merged_over_every_column(self):
        rows = [["BÁO CÁO KHO", None, None], [None, None, None], ["SKU", "Tồn", "Đếm"], ["A", 1, 2]]

        self.assertEqual(self.title_of("kho.xlsx", rows, "A1:C1"), "BÁO CÁO KHO")

    def test_title_right_above_the_column_names(self):
        rows = [["BÁO CÁO KHO", None, None], ["SKU", "Tồn", "Đếm"], ["A", 1, 2]]

        self.assertEqual(self.title_of("kho.xlsx", rows, "A1:C1"), "BÁO CÁO KHO")

    def test_column_group_from_the_first_column_is_not_a_title(self):
        # Docling splits it off as text like a title, but it covers 2 of the 3 columns.
        rows = [["Thông tin", None, None], ["Tên", "Tuổi", "Lương"], ["A", 1, 2]]

        self.assertEqual(self.title_of("nhan_su.xlsx", rows, "A1:B1"), "nhan_su")

    def test_label_on_another_sheet_is_not_a_title(self):
        folder = tempfile.mkdtemp()
        book = Workbook()
        book.active.append(["Ghi chú", None, None])
        book.active.merge_cells("A1:C1")
        data = book.create_sheet("Số liệu")
        data.append(["SKU", "Tồn", "Đếm"])
        data.append(["A", 1, 2])
        path = str(Path(folder) / "hai_sheet.xlsx")
        book.save(path)

        self.assertEqual(parse_document(path, self.converter).title, "hai_sheet")

    def test_merged_number_is_not_a_title(self):
        rows = [[2025, None, None], ["Q1", "Q2", "Q3"], [1, 2, 3]]

        self.assertEqual(self.title_of("quy.xlsx", rows, "A1:C1"), "quy")

    def test_long_merged_note_is_not_a_title(self):
        note = "Lưu ý: số liệu dưới đây là tạm tính. " * 10
        rows = [[note, None, None], [None, None, None], ["SKU", "Tồn", "Đếm"], ["A", 1, 2]]

        self.assertEqual(self.title_of("tam_tinh.xlsx", rows, "A1:C1"), "tam_tinh")

    def test_column_group_is_not_a_title(self):
        rows = [[None, "Năm 2025", None], ["Phòng", "Kế hoạch", "Thực chi"], ["A", 1, 2]]

        self.assertEqual(self.title_of("ngan_sach.xlsx", rows, "B1:C1"), "ngan_sach")

    def test_repeated_values_are_not_a_title(self):
        self.assertEqual(self.title_of("so_lieu.xlsx", [[0, 0, 0], [1, 2, 3]]), "so_lieu")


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
