import os
import tempfile
import unittest
import zipfile

import pymupdf

from eval.reference_text import UnsupportedFormatError, reference_text

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
CHART = "http://schemas.openxmlformats.org/drawingml/2006/chart"


class TestReferenceText(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def make_zip(self, name, parts):
        path = os.path.join(self.folder.name, name)
        with zipfile.ZipFile(path, "w") as archive:
            for part_name, xml in parts.items():
                archive.writestr(part_name, xml)
        return path

    def test_docx_joins_runs_of_one_paragraph(self):
        xml = (f'<w:document xmlns:w="{WORD}"><w:body><w:p><w:r><w:t>Khóa lịch</w:t></w:r>'
               f'<w:r><w:t> máy</w:t></w:r></w:p><w:p><w:r><w:t>Tổ máy</w:t></w:r></w:p></w:body></w:document>')
        text = reference_text(self.make_zip("a.docx", {"word/document.xml": xml}))
        self.assertEqual(text.split("\n"), ["Khóa lịch máy", "Tổ máy"])

    def test_xlsx_resolves_shared_strings_and_numbers(self):
        shared = f'<sst xmlns="{SHEET}"><si><t>Mã khách</t></si></sst>'
        sheet = (f'<worksheet xmlns="{SHEET}"><sheetData><row><c t="s"><v>0</v></c>'
                 f'<c><v>8000000</v></c><c t="str"><v>00017</v></c></row></sheetData></worksheet>')
        parts = {"xl/sharedStrings.xml": shared, "xl/worksheets/sheet1.xml": sheet}
        text = reference_text(self.make_zip("a.xlsx", parts))
        self.assertEqual(text, "Mã khách 8000000 00017")

    def test_pptx_reads_slides_notes_and_chart_values(self):
        slide = f'<s xmlns:a="{DRAWING}"><a:p><a:r><a:t>Tiêu đề</a:t></a:r></a:p></s>'
        note = f'<s xmlns:a="{DRAWING}"><a:p><a:r><a:t>Ghi chú</a:t></a:r></a:p></s>'
        chart = f'<c:chartSpace xmlns:c="{CHART}"><c:pt><c:v>97</c:v></c:pt></c:chartSpace>'
        parts = {"ppt/slides/slide1.xml": slide, "ppt/notesSlides/notesSlide1.xml": note,
                 "ppt/slides/charts/chart1.xml": chart}
        text = reference_text(self.make_zip("a.pptx", parts))
        for expected in ("Tiêu đề", "Ghi chú", "97"):
            self.assertIn(expected, text)

    def test_pdf(self):
        path = os.path.join(self.folder.name, "a.pdf")
        document = pymupdf.open()
        document.new_page().insert_text((50, 100), "Hoa don")
        document.save(path)
        document.close()
        self.assertIn("Hoa don", reference_text(path))

    def test_unknown_format(self):
        with self.assertRaises(UnsupportedFormatError):
            reference_text("a.txt")


if __name__ == "__main__":
    unittest.main()
