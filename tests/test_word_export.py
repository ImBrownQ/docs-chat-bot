import base64
import unittest
from io import BytesIO

from docx import Document

from generation.report import (FIELDS, NOT_IN_DOCUMENT, Report, ReportCell, ReportHighlight, ReportRow,
                               build_report_docx)
from generation.report.word import (CHARTS_HEADING, DRAFT_NOTE, HIGHLIGHTS_HEADING, NO_HIGHLIGHTS, TABLE_HEADING,
                                    TITLE)

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
SOURCE_A = "data/hop_dong_a.pdf"
SOURCE_B = "data/hop_dong_b.pdf"


def report_fixture(highlights=None):
    cells_a = (ReportCell("18.000.000 đồng", (3,), True), ReportCell("36.000.000 đồng", (3,), True),
               ReportCell("30/06/2027", (3,), True), ReportCell("Bên thuê", (3,), True))
    cells_b = (ReportCell("14.500.000 đồng", (2,), True), ReportCell("29.000.000 đồng", (2,), True),
               ReportCell("31/03/2027", (2,), True), ReportCell(NOT_IN_DOCUMENT))
    rows = (ReportRow(1, SOURCE_A, "Hợp đồng A", cells_a), ReportRow(2, SOURCE_B, "Hợp đồng B", cells_b))
    if highlights is None:
        highlights = (ReportHighlight("B hết hạn sớm hơn [2]", (2,)),)
    return Report(fields=FIELDS, rows=rows, highlights=highlights)


NAMES = {SOURCE_A: "Căn A-1205", SOURCE_B: "Căn B-0803"}


def open_docx(data):
    return Document(BytesIO(data))


class WordExportTest(unittest.TestCase):
    def test_report_document_holds_title_banner_highlights_and_table(self):
        data = build_report_docx(report_fixture(), NAMES)

        self.assertTrue(data.startswith(b"PK"))
        document = open_docx(data)
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        self.assertIn(TITLE, paragraphs)
        self.assertIn("Căn A-1205, Căn B-0803", paragraphs)
        self.assertIn(DRAFT_NOTE, paragraphs)
        self.assertIn(HIGHLIGHTS_HEADING, paragraphs)
        self.assertIn("B hết hạn sớm hơn [2]", paragraphs)
        self.assertIn(TABLE_HEADING, paragraphs)
        [table] = document.tables
        headers = [cell.text for cell in table.rows[0].cells]
        self.assertEqual(headers, ["Tài liệu", *[field.label for field in FIELDS], "Nguồn"])
        first = [cell.text for cell in table.rows[1].cells]
        self.assertEqual(first, ["Căn A-1205", "18.000.000 đồng", "36.000.000 đồng", "30/06/2027", "Bên thuê",
                                 "[1] trang 3"])
        second = [cell.text for cell in table.rows[2].cells]
        self.assertEqual(second[4], NOT_IN_DOCUMENT)
        self.assertEqual(second[-1], "[2] trang 2")

    def test_charts_are_embedded_with_their_captions(self):
        data = build_report_docx(report_fixture(), NAMES, [("Bảng giá · trang 1", PNG_1X1)])

        document = open_docx(data)
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        self.assertIn(CHARTS_HEADING, paragraphs)
        self.assertIn("Bảng giá · trang 1", paragraphs)
        self.assertEqual(len(document.inline_shapes), 1)

    def test_no_charts_means_no_chart_section(self):
        document = open_docx(build_report_docx(report_fixture(), NAMES))

        self.assertNotIn(CHARTS_HEADING, [paragraph.text for paragraph in document.paragraphs])
        self.assertEqual(len(document.inline_shapes), 0)

    def test_empty_highlights_use_the_fallback_sentence(self):
        document = open_docx(build_report_docx(report_fixture(highlights=()), NAMES))

        self.assertIn(NO_HIGHLIGHTS, [paragraph.text for paragraph in document.paragraphs])

    def test_names_fall_back_to_the_title_than_the_file_name(self):
        document = open_docx(build_report_docx(report_fixture(), {}))

        [table] = document.tables
        self.assertEqual(table.rows[1].cells[0].text, "Hợp đồng A")


if __name__ == "__main__":
    unittest.main()
