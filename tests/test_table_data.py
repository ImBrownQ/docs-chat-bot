import dataclasses
import unittest

from tests.store_fakes import make_chunk
from ui.components.charts.table_data import (
    Column,
    TableData,
    fits_one_axis,
    has_time_labels,
    read_number,
    read_table,
    read_table_parts,
)


def table_chunk(text, source="data/a.docx"):
    return dataclasses.replace(make_chunk(0, text), source=source, element_kinds=("table",))


def table_part(text, part, source="data/a.docx"):
    return dataclasses.replace(table_chunk(text, source), table_id=f"{source}#table-1", table_part=part)


class ReadNumberTest(unittest.TestCase):
    def test_vietnamese_and_plain_numbers(self):
        cases = {"18.600.000": 18600000, "1.200": 1200, "52,5": 52.5, "8000000": 8000000, "-3": -3, "(1.200)": -1200,
                 "18,600,000": 18600000, "1.234,5": 1234.5, "0": 0, "0,5": 0.5}
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(read_number(text, dot_is_decimal=False), (expected, ""))

    def test_dot_is_decimal_in_a_spreadsheet(self):
        self.assertEqual(read_number("52.125", dot_is_decimal=True), (52.125, ""))
        self.assertEqual(read_number("18.600.000", dot_is_decimal=True), (18600000, ""))

    def test_unit_is_kept(self):
        self.assertEqual(read_number("60%", False), (60, "%"))
        self.assertEqual(read_number("**1.200 đồng**", False), (1200, "đồng"))

    def test_what_is_not_surely_a_number_is_refused(self):
        for text in ("00017", "PO-12", "02/12/2026", "Ít nhất 95 phần trăm", "12 tháng 3", "1,234", "", "1.23.4"):
            with self.subTest(text):
                self.assertIsNone(read_number(text, dot_is_decimal=False))


class ReadTableTest(unittest.TestCase):
    def test_numeric_columns_are_kept_and_the_total_row_is_left_out(self):
        text = ("| Hạng mục | Số lượng | Dự toán | Ghi chú |\n|---|---|---|---|\n"
                "| Xe | 6 | 18.600.000 | gấp |\n| Bánh | 8 | | |\n| **Tổng cộng** | 14 | 21.800.000 | |")

        data = read_table(table_chunk(text))

        self.assertEqual(data, TableData(("Xe", "Bánh"), (Column("Số lượng", "", (6, 8)),), has_total=True))

    def test_title_and_note_rows_before_the_header_are_skipped(self):
        text = ("| CÔNG NỢ | CÔNG NỢ |\n|---|---|\n| Mã 01 | Mã 01 |\n| Khách | Dư cuối |\n| A | 10 |\n| B | 20 |")

        self.assertEqual(
            read_table(table_chunk(text)),
            TableData(("A", "B"), (Column("Dư cuối", "", (10, 20)),), False))

    def test_empty_cell_is_a_gap_not_a_zero(self):
        text = "| Tháng | Thu |\n|---|---|\n| 1 | 10 |\n| 2 | |\n| 3 | 30 |"

        self.assertEqual(read_table(table_chunk(text)).columns[0].values, (10, None, 30))

    def test_mixed_units_are_not_a_column(self):
        text = "| Mục | Giá |\n|---|---|\n| A | 10% |\n| B | 20 đồng |"

        self.assertIsNone(read_table(table_chunk(text)))

    def test_spreadsheet_decimals(self):
        text = "| Mục | Giá |\n|---|---|\n| A | 52.125 |\n| B | 20 |"

        self.assertEqual(read_table(table_chunk(text, "data/a.xlsx")).columns[0].values, (52.125, 20))

    def test_tables_that_would_make_a_misleading_chart_are_refused(self):
        header = "| Mục | Giá |\n|---|---|\n"
        repeated_labels = header + "| A | 1 |\n| A | 2 |"
        one_row = header + "| A | 1 |"
        for text in (repeated_labels, one_row, "không có bảng"):
            with self.subTest(text[:40]):
                self.assertIsNone(read_table(table_chunk(text)))

    def test_long_table_is_kept(self):
        header = "| Mục | Giá |\n|---|---|\n"
        text = header + "\n".join(f"| M{number} | {number} |" for number in range(1, 40))

        data = read_table(table_chunk(text))

        self.assertEqual(len(data.labels), 39)

    def test_paragraph_chunk_has_no_table(self):
        self.assertIsNone(read_table(make_chunk(0, "| A | B |\n|---|---|\n| x | 1 |\n| y | 2 |")))


HEADER = "| Tháng | Doanh thu |"
SEPARATOR = "|---|---|"


def months(start, end):
    return [f"| Tháng {number} | {number}00 |" for number in range(start, end + 1)]


class MergeTablePartsTest(unittest.TestCase):
    def test_all_parts_are_joined_in_part_order(self):
        first = table_part("\n".join([HEADER, SEPARATOR] + months(1, 8)), 0)
        second = table_part("\n".join([HEADER, SEPARATOR] + months(9, 12)), 1)

        data = read_table_parts([second, first])

        self.assertEqual(data.labels, tuple(f"Tháng {number}" for number in range(1, 13)))
        self.assertEqual(data.columns[0].values, tuple(number * 100 for number in range(1, 13)))

    def test_merged_long_table_has_no_row_limit(self):
        parts = [table_part("\n".join([HEADER, SEPARATOR] + months(start, start + 19)), index)
                 for index, start in enumerate((1, 21, 41))]

        data = read_table_parts(parts)

        self.assertEqual(len(data.labels), 60)

    def test_repeated_header_and_totals_are_left_out(self):
        first = table_part("\n".join([HEADER, SEPARATOR] + months(1, 4) + ["| Tổng cộng | 1000 |"]), 0)
        second = table_part("\n".join([HEADER, SEPARATOR] + months(5, 6) + ["| Tổng cộng | 2100 |"]), 1)

        data = read_table_parts([first, second])

        self.assertEqual(data.labels, ("Tháng 1", "Tháng 2", "Tháng 3", "Tháng 4", "Tháng 5", "Tháng 6"))
        self.assertTrue(data.has_total)

    def test_page_continuation_without_header_is_joined(self):
        first = table_part("\n".join([HEADER, SEPARATOR] + months(1, 4)), 0)
        second = table_part("\n".join(months(5, 6)), 1)

        data = read_table_parts([first, second])

        self.assertEqual(len(data.labels), 6)

    def test_parts_of_different_width_or_duplicate_labels_are_refused(self):
        first = table_part("\n".join([HEADER, SEPARATOR] + months(1, 2)), 0)
        wider = table_part("\n".join([HEADER + " | Khác |", "|---|---|---|", "| Tháng 3 | 300 | 30 |"]), 1)
        repeated = table_part("\n".join([HEADER, SEPARATOR] + months(2, 3)), 1)

        self.assertIsNone(read_table_parts([first, wider]))
        self.assertIsNone(read_table_parts([first, repeated]))


class ChartRulesTest(unittest.TestCase):
    def test_columns_of_another_unit_or_scale_need_their_own_axis(self):
        self.assertTrue(fits_one_axis([Column("a", "", (96, 21)), Column("b", "", (97, 23))]))
        self.assertFalse(fits_one_axis([Column("a", "%", (96, 21)), Column("b", "", (97, 23))]))
        self.assertFalse(fits_one_axis([Column("a", "", (6, 8)), Column("b", "", (18600000, 3200000))]))

    def test_time_labels(self):
        self.assertTrue(has_time_labels(("Tháng 1", "Tháng 2")))
        self.assertTrue(has_time_labels(("01/11/2026", "02/11/2026")))
        self.assertTrue(has_time_labels(("2026-W49", "2026-W50")))
        self.assertFalse(has_time_labels(("Tháng 1", "Kho B")))


if __name__ == "__main__":
    unittest.main()
