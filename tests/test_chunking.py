import unittest

from ingestion.chunking import chunk_document, embedding_text
from ingestion.models import Element, ParsedDocument

SOURCE = "f.pdf"
TITLE = "Chính sách"
TABLE_HEADER = "| Mức | Thời hạn |\n|---|---|"
DATA_ROW_COUNT = 50


def element(text, kind="paragraph", heading_path=("A",), page=1):
    return Element(SOURCE, page, kind, text, heading_path, None)


def document(elements, empty_pages=None):
    return ParsedDocument(SOURCE, TITLE, 1, list(elements), empty_pages or [], [])


def long_table():
    rows = [f"| mức {number} | {number} ngày |" for number in range(DATA_ROW_COUNT)]
    return TABLE_HEADER + "\n" + "\n".join(rows)


class TestGrouping(unittest.TestCase):
    def test_groups_elements_with_same_heading_path(self):
        chunks = chunk_document(document([element("p1"), element("p2")]))
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, "p1\n\np2")
        self.assertEqual(chunks[0].heading_path, ("A",))

    def test_heading_change_starts_new_chunk(self):
        chunks = chunk_document(document([element("p1", heading_path=("A",)), element("p2", heading_path=("B",))]))
        self.assertEqual([chunk.heading_path for chunk in chunks], [("A",), ("B",)])

    def test_heading_elements_are_not_in_text(self):
        heading = element("A", kind="heading", heading_path=())
        chunks = chunk_document(document([heading, element("p1")]))
        self.assertEqual(len(chunks), 1)
        self.assertNotIn("A", chunks[0].text)

    def test_budget_starts_new_chunk(self):
        paragraphs = [element("x" * 800) for _ in range(3)]
        chunks = chunk_document(document(paragraphs), max_chars=1800)
        self.assertEqual(len(chunks), 2)

    def test_long_single_paragraph_kept_whole(self):
        chunks = chunk_document(document([element("x" * 5000)]))
        self.assertEqual(len(chunks), 1)
        self.assertEqual(len(chunks[0].text), 5000)

    def test_no_elements_gives_no_chunks(self):
        self.assertEqual(chunk_document(document([])), [])

    def test_elements_on_empty_pages_are_kept(self):
        chunks = chunk_document(document([element("p1", page=2)], empty_pages=[2]))
        self.assertEqual(chunks[0].text, "p1")


class TestTables(unittest.TestCase):
    def test_table_is_its_own_chunk(self):
        elements = [element("p1"), element(TABLE_HEADER, kind="table"), element("p2")]
        chunks = chunk_document(document(elements))
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[1].element_kinds, ("table",))

    def test_long_table_split_repeats_header(self):
        chunks = chunk_document(document([element(long_table(), kind="table")]), max_chars=300)
        self.assertGreater(len(chunks), 1)
        data_rows = []
        for chunk in chunks:
            self.assertTrue(chunk.text.startswith(TABLE_HEADER + "\n"))
            data_rows.extend(chunk.text.splitlines()[2:])
        self.assertEqual(len(data_rows), DATA_ROW_COUNT)


class TestTableIdentity(unittest.TestCase):
    def table(self, rows, page=1, heading_path=("A",)):
        text = TABLE_HEADER + "\n" + "\n".join(rows)
        return element(text, kind="table", page=page, heading_path=heading_path)

    def test_parts_of_a_long_table_share_table_id_and_keep_order(self):
        chunks = chunk_document(document([element(long_table(), kind="table")]), max_chars=300)
        self.assertGreater(len(chunks), 1)
        self.assertEqual({chunk.table_id for chunk in chunks}, {"f.pdf#table-1"})
        self.assertEqual([chunk.table_part for chunk in chunks], list(range(len(chunks))))

    def test_consecutive_tables_with_the_same_header_are_one_table(self):
        first = self.table(["| mức 1 | 1 ngày |", "| mức 2 | 2 ngày |"], page=1)
        second = self.table(["| mức 3 | 3 ngày |", "| mức 4 | 4 ngày |"], page=2)
        chunks = chunk_document(document([first, second]))
        self.assertEqual({chunk.table_id for chunk in chunks}, {"f.pdf#table-1"})
        self.assertEqual([chunk.table_part for chunk in chunks], [0, 1])

    def test_table_on_next_page_without_repeated_header_continues(self):
        first = self.table(["| mức 1 | 1 ngày |", "| mức 2 | 2 ngày |"], page=1)
        second = Element(SOURCE, 2, "table", "| mức 3 | 3 ngày |\n|---|---|\n| mức 4 | 4 ngày |",
                         ("A",), None)
        chunks = chunk_document(document([first, second]))
        self.assertEqual({chunk.table_id for chunk in chunks}, {"f.pdf#table-1"})

    def test_table_with_a_different_header_on_next_page_starts_a_new_table(self):
        first = self.table(["| mức 1 | 1 ngày |", "| mức 2 | 2 ngày |"], page=1)
        second = Element(SOURCE, 2, "table", "| Bậc | Hạn |\n|---|---|\n| mức 3 | 3 ngày |\n| mức 4 | 4 ngày |",
                         ("A",), None)
        chunks = chunk_document(document([first, second]))
        self.assertEqual([chunk.table_id for chunk in chunks], ["f.pdf#table-1", "f.pdf#table-2"])

    def test_table_without_a_header_starts_a_new_table(self):
        first = element("chỉ có chữ", kind="table", page=1)
        second = self.table(["| mức 3 | 3 ngày |", "| mức 4 | 4 ngày |"], page=2)
        chunks = chunk_document(document([first, second]))
        self.assertEqual([chunk.table_id for chunk in chunks], ["f.pdf#table-1", "f.pdf#table-2"])

    def test_other_table_or_section_starts_a_new_table_id(self):
        same_header = self.table(["| mức 1 | 1 ngày |", "| mức 2 | 2 ngày |"])
        other_heading = self.table(["| mức 3 | 3 ngày |", "| mức 4 | 4 ngày |"], heading_path=("B",))
        chunks = chunk_document(document([same_header, other_heading]))
        self.assertEqual([chunk.table_id for chunk in chunks], ["f.pdf#table-1", "f.pdf#table-2"])

    def test_other_table_after_a_paragraph_is_separate(self):
        first = self.table(["| mức 1 | 1 ngày |", "| mức 2 | 2 ngày |"])
        second = self.table(["| mức 3 | 3 ngày |", "| mức 4 | 4 ngày |"])
        chunks = chunk_document(document([first, element("ghi chú"), second]))
        tables = [chunk for chunk in chunks if chunk.element_kinds == ("table",)]
        self.assertEqual([chunk.table_id for chunk in tables], ["f.pdf#table-1", "f.pdf#table-2"])

    def test_non_table_chunks_have_no_table_identity(self):
        chunk = chunk_document(document([element("p1")]))[0]
        self.assertEqual((chunk.table_id, chunk.table_part), (None, None))


class TestMetadata(unittest.TestCase):
    def test_pages_are_sorted_unique_without_none(self):
        elements = [element("p1", page=4), element("p2", page=3), element("p3", page=3)]
        self.assertEqual(chunk_document(document(elements))[0].pages, (3, 4))

    def test_pages_empty_for_formats_without_pages(self):
        self.assertEqual(chunk_document(document([element("p1", page=None)]))[0].pages, ())

    def test_chunk_ids_are_unique_and_ordered(self):
        elements = [element("p1", heading_path=("A",)), element("p2", heading_path=("B",))]
        chunk_ids = [chunk.chunk_id for chunk in chunk_document(document(elements))]
        self.assertEqual(chunk_ids, ["f.pdf#0", "f.pdf#1"])

    def test_chunk_carries_source_and_title(self):
        chunk = chunk_document(document([element("p1")]))[0]
        self.assertEqual((chunk.source, chunk.title), (SOURCE, TITLE))


class TestEmbeddingText(unittest.TestCase):
    def test_prefixes_title_and_heading_path(self):
        chunk = chunk_document(document([element("p1", heading_path=("A", "B"))]))[0]
        self.assertEqual(embedding_text(chunk), "Chính sách > A > B\np1")

    def test_title_not_repeated_when_path_starts_with_it(self):
        chunk = chunk_document(document([element("p1", heading_path=(TITLE, "A"))]))[0]
        self.assertEqual(embedding_text(chunk), "Chính sách > A\np1")

    def test_empty_path_uses_title(self):
        chunk = chunk_document(document([element("p1", heading_path=())]))[0]
        self.assertEqual(embedding_text(chunk), "Chính sách\np1")


if __name__ == "__main__":
    unittest.main()


class TestTableHeaderYears(unittest.TestCase):
    def table(self, header, rows, page=1, heading_path=("A",)):
        text = header + "\n" + "|" + "---|" * (header.count("|") - 1) + "\n" + "\n".join(rows)
        return element(text, kind="table", page=page, heading_path=heading_path)

    def test_new_table_with_year_column_names_is_not_merged(self):
        first = self.table("| Mục | 2024 | 2025 |", ["| A | 10 | 20 |", "| B | 30 | 40 |"], page=1)
        second = self.table("| Khoản | 2025 | 2026 |", ["| C | 50 | 60 |", "| D | 70 | 80 |"], page=2)

        chunks = chunk_document(document([first, second]))

        self.assertEqual([chunk.table_id for chunk in chunks], ["f.pdf#table-1", "f.pdf#table-2"])

    def test_data_row_starting_with_a_year_does_not_continue_a_different_table(self):
        first = self.table("| Mục | 2024 | 2025 |", ["| A | 10 | 20 |", "| B | 30 | 40 |"], page=1)
        second = self.table("| Khoản | Giá trị | 2026 |", ["| C | 50 | 60 |"], page=2)

        chunks = chunk_document(document([first, second]))

        self.assertEqual(chunks[-1].table_id, "f.pdf#table-2")
