import tempfile
import unittest

from ingestion.models import Chunk
from ingestion.store import count_rows, list_sources, open_table, replace_source, row_to_chunk

DIMENSIONS = 4


def make_chunk(source, index, text="nội dung"):
    return Chunk(
        chunk_id=f"{source}#{index}",
        source=source,
        title="Tiêu đề",
        heading_path=("Chương 1", "Mục 2"),
        text=text,
        pages=(1, 2),
        element_kinds=("paragraph", "table"),
    )


def vectors_for(chunks):
    vectors = []
    for index, _chunk in enumerate(chunks):
        vectors.append([float(index)] * DIMENSIONS)
    return vectors


def store(table, chunks):
    replace_source(table, chunks, vectors_for(chunks))


def stored_chunks(table):
    rows = table.to_arrow().to_pylist()
    chunks = [row_to_chunk(row) for row in rows]
    return sorted(chunks, key=chunk_sort_key)


def chunk_sort_key(chunk):
    return chunk.chunk_id


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.table = open_table(self.folder.name, dimensions=DIMENSIONS)


class TestReplaceSource(StoreTestCase):
    def test_replace_source_then_read_back(self):
        chunks = [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)]
        store(self.table, chunks)
        self.assertEqual(count_rows(self.table), 2)
        self.assertEqual(stored_chunks(self.table), chunks)

    def test_reopen_keeps_rows(self):
        store(self.table, [make_chunk("a.pdf", 0)])
        reopened = open_table(self.folder.name, dimensions=DIMENSIONS)
        self.assertEqual(count_rows(reopened), 1)

    def test_reindex_same_source_does_not_duplicate(self):
        chunks = [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)]
        store(self.table, chunks)
        store(self.table, chunks)
        self.assertEqual(count_rows(self.table), 2)

    def test_reindex_keeps_other_sources(self):
        store(self.table, [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)])
        store(self.table, [make_chunk("b.pdf", 0)])
        store(self.table, [make_chunk("a.pdf", 0, text="bản mới")])
        chunk_ids = [chunk.chunk_id for chunk in stored_chunks(self.table)]
        self.assertEqual(chunk_ids, ["a.pdf#0", "b.pdf#0"])

    def test_source_with_quote(self):
        chunks = [make_chunk("data/o'neil.pdf", 0)]
        store(self.table, chunks)
        store(self.table, chunks)
        self.assertEqual(count_rows(self.table), 1)

    def test_vector_count_must_match_chunks(self):
        chunks = [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)]
        with self.assertRaises(ValueError):
            replace_source(self.table, chunks, [[0.0] * DIMENSIONS])

    def test_wrong_dimension_keeps_old_rows(self):
        store(self.table, [make_chunk("a.pdf", 0)])
        with self.assertRaises(ValueError):
            replace_source(self.table, [make_chunk("a.pdf", 0)], [[0.0] * (DIMENSIONS + 1)])
        self.assertEqual(count_rows(self.table), 1)


class TestOpenTable(StoreTestCase):
    def test_open_handle_sees_rows_written_through_another_handle(self):
        # the UI keeps one handle open while the indexing CLI writes through its own
        writer = open_table(self.folder.name, dimensions=DIMENSIONS)
        store(writer, [make_chunk("a.pdf", 0)])
        self.assertEqual(count_rows(self.table), 1)


class TestListSources(StoreTestCase):
    def test_list_sources(self):
        store(self.table, [make_chunk("b.pdf", 0), make_chunk("b.pdf", 1)])
        store(self.table, [make_chunk("a.pdf", 0)])
        self.assertEqual(list_sources(self.table), ["a.pdf", "b.pdf"])

    def test_empty_table_has_no_sources(self):
        self.assertEqual(list_sources(self.table), [])


class TestTextIndex(StoreTestCase):
    def test_text_index_keeps_diacritics(self):
        store(self.table, [make_chunk("a.pdf", 0, text="bán hàng"), make_chunk("a.pdf", 1, text="bàn ghế")])
        rows = self.table.search("bán", query_type="fts").to_list()
        texts = [row["text"] for row in rows]
        self.assertEqual(texts, ["bán hàng"])


if __name__ == "__main__":
    unittest.main()
