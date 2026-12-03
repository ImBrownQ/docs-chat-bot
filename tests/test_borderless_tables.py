import unittest

from ingestion.pdf.borderless_tables import extract_borderless_tables
from tests.text_lines import make_line


def row(block, y, cells, columns=(99, 296, 411)):
    return [make_line(text, x, y, block) for text, x in zip(cells, columns)]


class TestBorderlessTables(unittest.TestCase):
    def test_aligned_rows_become_a_markdown_table(self):
        lines = row(11, 252, ["Cụm", "Tầng", "Giờ khôi phục"]) + row(12, 286, ["Khối B1", "1", "09"])
        remaining, tables = extract_borderless_tables(lines)
        self.assertEqual(remaining, [])
        self.assertEqual(tables[0].kind, "table")
        self.assertEqual(tables[0].text,
                         "| Cụm | Tầng | Giờ khôi phục |\n| --- | --- | --- |\n| Khối B1 | 1 | 09 |")

    def test_result_does_not_depend_on_box_height(self):
        lines = []
        for block, y in ((11, 252), (12, 286)):
            lines += [make_line("a", 99, y, block, height=8), make_line("b", 296, y, block, height=8)]
        self.assertEqual(len(extract_borderless_tables(lines)[1]), 1)

    def test_two_column_prose_in_separate_blocks_is_not_a_table(self):
        lines = [make_line("Tủ điện tổng khu B", 92, 174, 3), make_line("Đầu mối trực ca", 317, 174, 8),
                 make_line("trì từ 07 giờ", 92, 190, 4), make_line("thuật. Các thiết bị", 317, 190, 9)]
        remaining, tables = extract_borderless_tables(lines)
        self.assertEqual((remaining, tables), (lines, []))

    def test_single_signature_row_is_not_a_table(self):
        lines = row(10, 739, ["Người lập chứng từ", "Người kiểm tra"], (43, 485))
        self.assertEqual(extract_borderless_tables(lines), (lines, []))

    def test_misaligned_or_distant_rows_are_not_joined(self):
        first = row(1, 100, ["a", "b"], (50, 200))
        misaligned = first + row(2, 130, ["c", "d"], (50, 260))
        distant = first + row(2, 400, ["c", "d"], (50, 200))
        self.assertEqual(extract_borderless_tables(misaligned)[1], [])
        self.assertEqual(extract_borderless_tables(distant)[1], [])

    def test_long_cells_are_prose_not_a_table(self):
        long_text = "một câu văn rất dài không thể là một ô bảng bình thường được"
        lines = row(1, 100, [long_text, long_text], (50, 400)) + row(2, 116, [long_text, long_text], (50, 400))
        self.assertEqual(extract_borderless_tables(lines)[1], [])


if __name__ == "__main__":
    unittest.main()
