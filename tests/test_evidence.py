import dataclasses
import unittest

from generation.evidence import compact_tables, in_table_order
from tests.test_citations import labelled_chunk


def table_chunk(index, table_id, table_part):
    return dataclasses.replace(labelled_chunk(index=index), table_id=table_id, table_part=table_part)


class InTableOrderTest(unittest.TestCase):
    def test_parts_of_one_table_swap_into_reading_order(self):
        second = table_chunk(4, "a#table-1", 1)
        first = table_chunk(3, "a#table-1", 0)

        self.assertEqual(in_table_order((second, first)), (first, second))

    def test_other_chunks_and_other_tables_keep_their_rank(self):
        paragraph = labelled_chunk(index=0)
        late = table_chunk(5, "a#table-1", 2)
        other = table_chunk(9, "b#table-1", 1)
        early = table_chunk(3, "a#table-1", 0)

        self.assertEqual(in_table_order((late, paragraph, other, early)), (early, paragraph, other, late))

    def test_no_chunks(self):
        self.assertEqual(in_table_order(()), ())


class CompactTablesTest(unittest.TestCase):
    def test_separator_line_is_shortened(self):
        self.assertEqual(compact_tables("| Mã | Giá |\n|----------|:-------:|\n| A | 1 |"),
                         "| Mã | Giá |\n|---|:---:|\n| A | 1 |")

    def test_merged_title_row_is_written_once(self):
        self.assertEqual(compact_tables("| TỒN KHO | TỒN KHO | TỒN KHO |\n|------|------|------|\n| A | 1 | 2 |"),
                         "| TỒN KHO |\n|---|---|---|\n| A | 1 | 2 |")

    def test_equal_values_in_a_data_row_are_kept(self):
        text = "| Quý 1 | Quý 2 |\n|---|---|\n| 0 | 0 |"

        self.assertEqual(compact_tables(text), text)

    def test_a_data_row_of_dashes_is_not_a_separator(self):
        text = "| Mã | Ghi chú |\n|---|---|\n| 1 | 1 |\n| ---- | ---- |\n| 2 | 3 |"

        self.assertEqual(compact_tables(text), text)

    def test_equal_numbers_in_the_first_row_are_values_not_a_title(self):
        text = "| 0 | 0 |\n|---|---|\n| 1 | 2 |"

        self.assertEqual(compact_tables(text), text)

    def test_each_table_in_a_chunk_is_compacted(self):
        table = "| Mã | Giá |\n|------|------|\n| A | 1 |"
        short = "| Mã | Giá |\n|---|---|\n| A | 1 |"

        self.assertEqual(compact_tables(f"{table}\n\n{table}"), f"{short}\n\n{short}")

    def test_empty_header_and_plain_text_are_kept(self):
        for text in ("| | |\n|---|---|\n| A | 1 |", "Mục 1 ------ hết\nDòng hai", ""):
            with self.subTest(text=text):
                self.assertEqual(compact_tables(text), text)


if __name__ == "__main__":
    unittest.main()
