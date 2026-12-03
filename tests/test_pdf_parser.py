import os
import re
import tempfile
import unittest
import unicodedata
from functools import partial

import pymupdf

from ingestion.pdf.parser import PdfParseError, parse_pdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
HEADER_FOOTER_FONT_SIZE = 8.0   # largest font used by header/footer in data/
MIN_WORD_RECALL = 0.99


def build_pdf(page_drawers, path, **save_options):
    """page_drawers: list of callables(page). Returns path."""
    document = pymupdf.open()
    for draw_page in page_drawers:
        draw_page(document.new_page())
    document.save(path, **save_options)
    document.close()
    return path


def draw_page_with_header_footer(page, number):
    page.insert_text((50, 30), "ACME | Noi bo", fontsize=8)
    page.insert_text((50, 100), f"Noi dung rieng trang {number} voi so lieu {number}00", fontsize=10)
    page.insert_text((500, 770), f"Trang {number}", fontsize=8)


def text_of(parsed, *kinds):
    return "\n".join(element.text for element in parsed.elements if not kinds or element.kind in kinds)


def split_words(text):
    normalized = unicodedata.normalize("NFC", text)
    return set(re.findall(r"[\w%,.+\-]+", normalized))


def read_text_lines(path):
    """Yields the spans of every text line in the PDF."""
    with pymupdf.open(path) as document:
        for page in document:
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    yield line["spans"]


def raw_words_without_header(path):
    words = set()
    for spans in read_text_lines(path):
        largest_size = max(span["size"] for span in spans)
        if largest_size <= HEADER_FOOTER_FONT_SIZE:
            continue
        line_text = "".join(span["text"] for span in spans)
        words |= split_words(line_text)
    return words


class Base(unittest.TestCase):
    def setUp(self):
        self._temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp_directory.cleanup)

    def temp_path(self, name="t.pdf"):
        return os.path.join(self._temp_directory.name, name)


class TestEdgeCases(Base):
    def test_header_footer_removed_body_kept(self):
        page_drawers = [partial(draw_page_with_header_footer, number=number) for number in (1, 2, 3)]
        parsed = parse_pdf(build_pdf(page_drawers, self.temp_path()))
        text = text_of(parsed)
        self.assertNotIn("ACME", text)
        self.assertNotIn("Trang", text)
        for number in (1, 2, 3):
            self.assertIn(f"so lieu {number}00", text)

    def test_repeated_body_text_not_stripped(self):
        # Same sentence in mid-page on every page is content, not a header
        def draw(page):
            page.insert_text((50, 400), "Cau lap lai giua trang", fontsize=10)

        parsed = parse_pdf(build_pdf([draw, draw, draw], self.temp_path()))
        self.assertEqual(text_of(parsed).count("Cau lap lai giua trang"), 3)

    def test_scanned_page_flagged_not_dropped_silently(self):
        pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 80), False)
        pixmap.clear_with(200)

        def draw_text_page(page):
            page.insert_text((50, 100), "Trang co chu binh thuong de doc", fontsize=10)

        def draw_scanned_page(page):
            page.insert_image(pymupdf.Rect(50, 50, 500, 700), pixmap=pixmap)

        parsed = parse_pdf(build_pdf([draw_text_page, draw_scanned_page], self.temp_path()))
        self.assertEqual(parsed.needs_ocr_pages, [2])
        self.assertEqual(parsed.page_count, 2)

    def test_blank_page_is_not_ocr(self):
        parsed = parse_pdf(build_pdf([lambda page: None], self.temp_path()))
        self.assertEqual(parsed.elements, [])
        self.assertEqual(parsed.needs_ocr_pages, [])

    def test_encrypted(self):
        def draw(page):
            page.insert_text((50, 100), "bi mat", fontsize=10)

        path = build_pdf([draw], self.temp_path(),
                         encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
        with self.assertRaises(PdfParseError) as context:
            parse_pdf(path)
        self.assertIn("t.pdf", str(context.exception))
        with self.assertRaises(PdfParseError):
            parse_pdf(path, password="sai")
        self.assertIn("bi mat", text_of(parse_pdf(path, password="pw")))

    def test_corrupt_and_missing(self):
        corrupt_path = self.temp_path("bad.pdf")
        with open(corrupt_path, "wb") as file:
            file.write(b"this is not a pdf")
        with self.assertRaises(PdfParseError) as context:
            parse_pdf(corrupt_path)
        self.assertIn("bad.pdf", str(context.exception))
        with self.assertRaises(PdfParseError):
            parse_pdf(self.temp_path("nope.pdf"))

    def test_heading_path_and_levels(self):
        def draw(page):
            page.insert_text((50, 60), "Tieu de lon", fontsize=22)
            y = 100
            for index in range(6):
                page.insert_text((50, y), f"Doan van ban thuong so {index} kha dai de lam co chu than bai.", fontsize=10)
                y += 40
            page.insert_text((50, y), "Muc con", fontsize=14)
            page.insert_text((50, y + 40), "Noi dung muc con o day", fontsize=10)

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        headings = [(element.kind, element.text) for element in parsed.elements if element.kind == "heading"]
        self.assertEqual(headings, [("heading", "Tieu de lon"), ("heading", "Muc con")])
        last = parsed.elements[-1]
        self.assertEqual(last.text, "Noi dung muc con o day")
        self.assertEqual(last.heading_path, ("Tieu de lon", "Muc con"))
        first_body = next(element for element in parsed.elements if element.kind == "paragraph")
        self.assertEqual(first_body.heading_path, ("Tieu de lon",))

    def test_bold_oneliner_is_heading_bold_sentence_is_not(self):
        def draw(page):
            y = 100
            for index in range(5):
                page.insert_text((50, y), f"Doan van ban thuong so {index} kha dai de lam co chu than bai.", fontsize=10)
                y += 30
            page.insert_text((50, y), "Muc phu dam", fontsize=10, fontname="hebo")
            page.insert_text((50, y + 30), "Cau dam ket thuc bang dau cham.", fontsize=10, fontname="hebo")

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        headings = [element.text for element in parsed.elements if element.kind == "heading"]
        self.assertEqual(headings, ["Muc phu dam"])

    def test_bullets_merged_into_one_list(self):
        def draw(page):
            for index, y in enumerate((100, 120, 140)):
                page.insert_text((50, y), f"- muc so {index}", fontsize=10)

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        lists = [element for element in parsed.elements if element.kind == "list"]
        self.assertEqual(len(lists), 1)
        self.assertEqual(lists[0].text.count("\n"), 2)

    def test_two_columns_read_column_by_column(self):
        def draw(page):
            page.insert_text((50, 100), "L1 trai mot", fontsize=10)
            page.insert_text((330, 110), "R1 phai mot", fontsize=10)
            page.insert_text((50, 300), "L2 trai hai", fontsize=10)
            page.insert_text((330, 310), "R2 phai hai", fontsize=10)

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        order = [element.text.split()[0] for element in parsed.elements]
        self.assertEqual(order, ["L1", "L2", "R1", "R2"])

    def test_rotated_page_reads_in_visual_order(self):
        # landscape content, embedded sideways in a portrait page, shown upright via /Rotate
        source = pymupdf.open()
        source_page = source.new_page(width=792, height=612)
        source_page.insert_text((50, 100), "Dong tren cung", fontsize=10)
        source_page.insert_text((50, 300), "Dong ben duoi", fontsize=10)

        def draw(page):
            page.show_pdf_page(page.rect, source, 0, rotate=90)
            page.set_rotation(90)

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        self.assertEqual([element.text for element in parsed.elements], ["Dong tren cung", "Dong ben duoi"])

    def test_long_prose_in_box_stays_paragraph(self):
        def draw(page):
            page.draw_rect(pymupdf.Rect(50, 100, 560, 200))
            page.insert_text((60, 130), "Day la mot cau rat dai nam trong khung vien nhung van la van ban thuong.", fontsize=10)

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        self.assertEqual([element.kind for element in parsed.elements], ["paragraph"])

    def test_table_to_markdown_in_reading_order(self):
        def draw(page):
            page.insert_text((50, 60), "Truoc bang", fontsize=10)
            column_edges = [50, 200, 350]
            row_edges = [100, 130, 175, 205]
            for y in row_edges:
                page.draw_line((column_edges[0], y), (column_edges[-1], y))
            for x in column_edges:
                page.draw_line((x, row_edges[0]), (x, row_edges[-1]))
            page.insert_text((55, 120), "Ten", fontsize=9)
            page.insert_text((205, 120), "Gia tri", fontsize=9)
            page.insert_text((55, 150), "a|b", fontsize=9)          # pipe must be escaped
            page.insert_text((205, 150), "42", fontsize=9)
            page.insert_text((55, 195), "x", fontsize=9)            # empty cell next to it
            page.insert_text((50, 260), "Sau bang", fontsize=10)

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        self.assertEqual([element.kind for element in parsed.elements], ["paragraph", "table", "paragraph"])
        table_rows = parsed.elements[1].text.split("\n")
        self.assertEqual(table_rows[0], "| Ten | Gia tri |")
        self.assertEqual(table_rows[1], "| --- | --- |")
        self.assertEqual(table_rows[2], r"| a\|b | 42 |")
        self.assertEqual(len(table_rows), 4)
        # cell text must not leak into surrounding paragraphs
        self.assertNotIn("42", text_of(parsed, "paragraph"))

    def test_chart_text_tagged_figure_not_paragraph(self):
        def draw(page):
            page.insert_text((50, 60), "Doan van truoc bieu do", fontsize=10)
            page.draw_rect(pymupdf.Rect(100, 100, 480, 280))
            page.draw_line((100, 200), (480, 200))
            page.insert_text((110, 120), "Thang 6", fontsize=8)
            page.insert_text((110, 140), "12", fontsize=8)
            page.insert_text((50, 330), "Doan van sau bieu do", fontsize=10)

        parsed = parse_pdf(build_pdf([draw], self.temp_path()))
        self.assertEqual([element.kind for element in parsed.elements], ["paragraph", "figure", "paragraph"])
        self.assertIn("Thang 6", parsed.elements[1].text)
        self.assertNotIn("Thang 6", text_of(parsed, "paragraph"))


class TestSampleData(Base):
    """Empirical check on real files in data/: nothing lost, noise removed."""

    def test_recall_and_noise(self):
        names = [name for name in sorted(os.listdir(DATA)) if name.endswith(".pdf")]
        if not names:
            self.skipTest("no sample pdf")
        for name in names:
            self.check_recall_and_noise(name)

    def check_recall_and_noise(self, name):
        path = os.path.join(DATA, name)
        parsed = parse_pdf(path)
        text = text_of(parsed)
        found = split_words(text)
        expected = raw_words_without_header(path)
        recall = len(expected & found) / len(expected)
        missing = sorted(expected - found)[:15]
        self.assertGreaterEqual(recall, MIN_WORD_RECALL, f"{name}: recall {recall:.3f} missing {missing}")
        self.assertNotIn("TÀI LIỆU MẪU", text, name)
        self.assertNotRegex(text, r"(?m)^Trang \d+$", name)
        self.assertEqual(parsed.needs_ocr_pages, [], name)

    def test_concrete_facts(self):
        self.check_finance_report_facts()
        self.check_work_policy_facts()

    def check_finance_report_facts(self):
        report = parse_pdf(os.path.join(DATA, "bao_cao_tai_chinh_quan_tri_quy_3_2026.pdf"))
        tables = text_of(report, "table")
        self.assertIn("| Chỉ tiêu | Thực hiện | Kế hoạch | Chênh lệch | Quý trước |", tables)
        self.assertIn("| Doanh thu | 38,6 tỷ | 37,0 tỷ | +4,3% | 36,9 tỷ |", tables)
        self.assertIn("Dưới 9,5 tỷ", tables)
        figures = [element for element in report.elements if element.kind == "figure"]
        self.assertEqual(len(figures), 1)
        self.assertIn("Tháng 9", text_of(report, "figure"))
        self.assertNotIn("Tháng 9", text_of(report, "paragraph", "list"))
        headings = [element.text for element in report.elements if element.kind == "heading"]
        self.assertIn("Phân tích chi phí", headings)

    def check_work_policy_facts(self):
        policy = parse_pdf(os.path.join(DATA, "chinh_sach_lam_viec_linh_hoat_2026.pdf"))
        tables = text_of(policy, "table")
        self.assertIn("9 giờ 30 đến 16 giờ", tables)  # multi-line cell joined
        self.assertNotIn("\n9 giờ", tables)
        item = next(element for element in policy.elements if "Nhân viên đã hoàn thành thử việc" in element.text)
        self.assertEqual(item.kind, "list")
        self.assertEqual(item.page, 1)
        self.assertEqual(item.heading_path[-1], "Đối tượng đủ điều kiện")
        self.assertEqual(policy.title, "Chính sách làm việc linh hoạt")


if __name__ == "__main__":
    unittest.main()
