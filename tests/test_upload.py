import contextlib
import io
import tempfile
import unicodedata
import unittest
from pathlib import Path

from ingestion.document_kind import CONTRACT
from ingestion.file_status import load_statuses
from ingestion.models import ParseError
from ingestion.store import count_rows
from ingestion.upload import UploadError, index_uploads, safe_file_name, save_upload
from tests.store_fakes import memory_files_table, memory_table
from tests.test_index import CountingConverter, FakeEmbedder, titled_document, two_section_document
from tests.tiny_docx import write_tiny_docx


def tiny_docx_bytes(text="Mã kho là KHO-7788."):
    path = Path(tempfile.mkdtemp()) / "x.docx"
    write_tiny_docx(str(path), [text])
    return path.read_bytes()


class TestSafeFileName(unittest.TestCase):
    def test_folders_in_the_name_are_dropped(self):
        self.assertEqual(safe_file_name("../../etc/x.pdf"), "x.pdf")
        self.assertEqual(safe_file_name("C:\\Users\\a\\bao_cao.docx"), "bao_cao.docx")

    def test_vietnamese_name_is_kept_in_one_unicode_form(self):
        decomposed = unicodedata.normalize("NFD", "Báo cáo quý 3.PDF")

        self.assertEqual(safe_file_name(decomposed), unicodedata.normalize("NFC", "Báo cáo quý 3.PDF"))

    def test_unsupported_type_is_refused(self):
        with self.assertRaises(UploadError):
            safe_file_name("ghi_chu.txt")

    def test_control_characters_and_long_names_are_refused(self):
        for name in ("a\x00.docx", "a\nb.docx", "ữ" * 100 + ".docx"):
            with self.subTest(name=name[:10]), self.assertRaises(UploadError):
                safe_file_name(name)

    def test_name_without_a_stem_is_refused(self):
        for name in ("", ".pdf", "..", "thu_muc/"):
            with self.subTest(name=name), self.assertRaises(UploadError):
                safe_file_name(name)


class TestSaveUpload(unittest.TestCase):
    def test_saves_under_the_safe_name_and_overwrites(self):
        folder = Path(tempfile.mkdtemp()) / "uploads"       # created on first save

        first = save_upload("../a.docx", b"one", folder)
        second = save_upload("a.docx", b"two", folder)

        self.assertEqual(first, folder / "a.docx")
        self.assertEqual(second, first)
        self.assertEqual(first.read_bytes(), b"two")


class TestIndexUploads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.table = memory_table()
        self.files_table = memory_files_table()

    def upload(self, name, converter, kind=None, auto_kind=False):
        path = save_upload(name, tiny_docx_bytes(), self.root / "uploads")
        with contextlib.redirect_stdout(io.StringIO()):
            return list(index_uploads([path], converter, FakeEmbedder(), self.table, self.files_table, "k1",
                                      root=self.root, kind=kind, auto_kind=auto_kind))

    def test_new_file_is_indexed_and_reported(self):
        [result] = self.upload("a.docx", CountingConverter(two_section_document()))

        self.assertEqual((result.source, result.status, result.chunk_count), ("uploads/a.docx", "ok", 2))
        self.assertEqual(count_rows(self.table), 2)

    def test_same_file_again_is_skipped(self):
        converter = CountingConverter(two_section_document())
        self.upload("a.docx", converter)

        [result] = self.upload("a.docx", converter)

        self.assertEqual(result.status, "skipped")
        self.assertEqual(converter.converted, ["a.docx"])

    def test_chosen_kind_is_recorded(self):
        self.upload("a.docx", CountingConverter(two_section_document()), kind="Bảng giá")

        self.assertEqual(load_statuses(self.files_table)[0].kind, "Bảng giá")

    def test_auto_kind_after_a_chosen_kind_guesses_again(self):
        converter = CountingConverter(titled_document("Hợp đồng thuê nhà"))
        self.upload("a.docx", converter, kind="Bảng giá")
        self.assertEqual(load_statuses(self.files_table)[0].kind, "Bảng giá")

        self.upload("a.docx", converter, auto_kind=True)

        status = load_statuses(self.files_table)[0]
        self.assertEqual((status.kind, status.kind_chosen), (CONTRACT, False))

    def test_upload_without_kind_keeps_a_chosen_kind(self):
        converter = CountingConverter(titled_document("Hợp đồng thuê nhà"))
        self.upload("a.docx", converter, kind="Bảng giá")

        self.upload("a.docx", converter)

        status = load_statuses(self.files_table)[0]
        self.assertEqual((status.kind, status.kind_chosen), ("Bảng giá", True))

    def test_parse_error_then_auto_kind_uses_a_new_guess(self):
        failing = CountingConverter(titled_document("Hợp đồng thuê nhà"), failures={"a.docx": ParseError("hỏng")})
        self.upload("a.docx", failing, kind="Bảng giá")

        self.upload("a.docx", CountingConverter(titled_document("Hợp đồng thuê nhà")), auto_kind=True)

        status = load_statuses(self.files_table)[0]
        self.assertEqual((status.kind, status.kind_chosen), (CONTRACT, False))

    def test_parse_error_is_reported_with_its_reason(self):
        converter = CountingConverter(failures={"a.docx": ParseError("hỏng")})

        [result] = self.upload("a.docx", converter)

        self.assertEqual(result.status, "parse_error")
        self.assertIn("hỏng", result.detail)


if __name__ == "__main__":
    unittest.main()
