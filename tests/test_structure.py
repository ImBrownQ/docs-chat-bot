import unittest

from ingestion.pdf.structure import build_text_items
from tests.text_lines import make_line


def texts(lines):
    return [item.text for item in build_text_items(lines, 10.0, {})]


class TestWrappedParagraph(unittest.TestCase):
    def test_wrapped_line_in_next_block_is_joined(self):
        lines = [make_line("Người mua thanh toán trong 15", 43, 162, 3),
                 make_line("ngày kể từ ngày nhận chứng từ.", 43, 178, 4)]
        self.assertEqual(texts(lines), ["Người mua thanh toán trong 15 ngày kể từ ngày nhận chứng từ."])

    def test_result_does_not_depend_on_box_height(self):
        # importing pymupdf4llm shrinks every line box from 10pt to 8pt
        lines = [make_line("Tủ điện sẽ được bảo", 92, 174, 3, height=8),
                 make_line("trì từ 07 giờ", 92, 190, 4, height=8)]
        self.assertEqual(len(texts(lines)), 1)

    def test_wrapped_line_may_start_with_a_date(self):
        lines = [make_line("trì từ 07 giờ đến 09 giờ ngày", 92, 190, 4),
                 make_line("06/12/2026. Các nhóm vận hành", 92, 206, 5)]
        self.assertEqual(len(texts(lines)), 1)

    def test_larger_gap_is_a_new_paragraph(self):
        lines = [make_line("Người mua: Công ty Bến Mây", 43, 477, 12),
                 make_line("Kỳ đối soát: 01/11/2026", 43, 496, 13)]
        self.assertEqual(len(texts(lines)), 2)

    def test_finished_sentence_is_not_continued(self):
        lines = [make_line("Câu đã kết thúc.", 43, 162, 1), make_line("Đoạn khác", 43, 178, 2)]
        self.assertEqual(len(texts(lines)), 2)

    def test_numbered_rows_with_wide_spacing_stay_apart(self):
        lines = [make_line("01 Lịch khảo sát được xác nhận", 39, 461, 11),
                 make_line("02 Đội kỹ thuật làm việc", 39, 480, 12)]
        self.assertEqual(len(texts(lines)), 2)

    def test_next_column_is_not_a_continuation(self):
        lines = [make_line("khi rời ca", 92, 238, 7), make_line("Đầu mối trực ca", 317, 174, 8)]
        self.assertEqual(len(texts(lines)), 2)

    def test_other_indent_size_or_weight_is_not_a_continuation(self):
        first = make_line("Dòng thứ nhất", 43, 162, 1)
        for second in (make_line("thụt vào", 60, 178, 2), make_line("cỡ khác", 43, 178, 2, size=9.0),
                       make_line("chữ đậm", 43, 178, 2, bold=True)):
            self.assertEqual(len(texts([first, second])), 2, second.text)

    def test_bullet_starts_a_new_item(self):
        lines = [make_line("- mục một", 43, 162, 1), make_line("- mục hai", 43, 178, 2)]
        self.assertEqual(len(texts(lines)), 2)


if __name__ == "__main__":
    unittest.main()
