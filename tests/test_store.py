import dataclasses
import unittest

import httpx

from ingestion.models import Chunk
from ingestion.qdrant import build_client
from ingestion.store import (
    chunk_payload,
    count_rows,
    has_source,
    list_source_chunks,
    list_sources,
    list_titles,
    metadata_to_chunk,
    open_chunks,
    payload_to_chunk,
    replace_source,
)
from tests.store_fakes import DIMENSIONS, WordSparse, memory_client, memory_table


def make_chunk(source, index, text="nội dung", heading_path=("Chương 1", "Mục 2")):
    return Chunk(
        chunk_id=f"{source}#{index}",
        source=source,
        title="Tiêu đề",
        heading_path=heading_path,
        text=text,
        pages=(1, 2),
        element_kinds=("paragraph", "table"),
    )


def vectors_for(chunks):
    vectors = []
    for index, _chunk in enumerate(chunks):
        vectors.append([float(index) + 1.0] * DIMENSIONS)
    return vectors


def store(table, chunks):
    replace_source(table, chunks, vectors_for(chunks))


def stored_chunks(table):
    points, _next = table.client.scroll(table.name, limit=100)
    chunks = [payload_to_chunk(point.payload) for point in points]
    return sorted(chunks, key=chunk_sort_key)


def chunk_sort_key(chunk):
    return chunk.chunk_id


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.client = memory_client()
        self.table = memory_table(self.client)


class TestPayload(unittest.TestCase):
    def test_round_trip_keeps_every_field(self):
        chunk = make_chunk("a.pdf", 0, heading_path=())

        self.assertEqual(payload_to_chunk(chunk_payload(chunk)), chunk)

    def test_table_identity_is_kept(self):
        chunk = dataclasses.replace(make_chunk("a.pdf", 0), table_id="a.pdf#table-1", table_part=2)

        self.assertEqual(payload_to_chunk(chunk_payload(chunk)), chunk)

    def test_old_payload_without_table_identity_still_reads(self):
        chunk = make_chunk("a.pdf", 0)
        metadata = {key: value for key, value in chunk_payload(chunk)["metadata"].items()
                    if key not in ("table_id", "table_part")}

        self.assertEqual(metadata_to_chunk("nội dung", metadata), chunk)

    def test_layout_is_the_one_langchain_reads(self):
        payload = chunk_payload(make_chunk("a.pdf", 0, text="Bảng giá"))

        self.assertEqual(payload["page_content"], "Bảng giá")
        self.assertEqual(payload["metadata"]["source"], "a.pdf")


class TestReplaceSource(StoreTestCase):
    def test_replace_source_then_read_back(self):
        chunks = [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)]
        store(self.table, chunks)
        self.assertEqual(count_rows(self.table), 2)
        self.assertEqual(stored_chunks(self.table), chunks)

    def test_reopen_keeps_rows(self):
        store(self.table, [make_chunk("a.pdf", 0)])
        reopened = open_chunks(self.client, WordSparse(), dimensions=DIMENSIONS)
        self.assertEqual(count_rows(reopened), 1)

    def test_reindex_same_source_does_not_duplicate(self):
        chunks = [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)]
        store(self.table, chunks)
        store(self.table, chunks)
        self.assertEqual(count_rows(self.table), 2)

    def test_reindex_drops_chunks_the_new_version_does_not_have(self):
        store(self.table, [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)])
        store(self.table, [make_chunk("b.pdf", 0)])
        store(self.table, [make_chunk("a.pdf", 0, text="bản mới")])
        chunks = stored_chunks(self.table)
        self.assertEqual([chunk.chunk_id for chunk in chunks], ["a.pdf#0", "b.pdf#0"])
        self.assertEqual(chunks[0].text, "bản mới")

    def test_source_with_quote(self):
        chunks = [make_chunk("data/o'neil.pdf", 0)]
        store(self.table, chunks)
        store(self.table, chunks)
        self.assertEqual(count_rows(self.table), 1)

    def test_vector_count_must_match_chunks(self):
        chunks = [make_chunk("a.pdf", 0), make_chunk("a.pdf", 1)]
        with self.assertRaises(ValueError):
            replace_source(self.table, chunks, [[1.0] * DIMENSIONS])

    def test_wrong_dimension_keeps_old_rows(self):
        store(self.table, [make_chunk("a.pdf", 0)])
        with self.assertRaises(ValueError):
            replace_source(self.table, [make_chunk("a.pdf", 0)], [[1.0] * (DIMENSIONS + 1)])
        self.assertEqual(count_rows(self.table), 1)

    def test_keyword_vectors_come_from_the_chunk_text(self):
        store(self.table, [make_chunk("a.pdf", 0, text="bán hàng")])
        [point], _next = self.client.scroll(self.table.name, with_vectors=True)
        self.assertEqual(point.vector["sparse"].indices, WordSparse().embed_query("bán hàng").indices)


class TestOpen(unittest.TestCase):
    def test_opening_does_not_call_the_server(self):
        # the CLIs and the UI open the store before their error handling starts
        def refuse(request):
            raise httpx.ConnectError("refused", request=request)

        client = build_client("http://qdrant.test:6333", transport=httpx.MockTransport(refuse))
        open_chunks(client, WordSparse(), dimensions=DIMENSIONS)

    def test_store_never_written_reads_as_empty(self):
        table = memory_table()
        self.assertEqual(count_rows(table), 0)
        self.assertEqual(list_sources(table), [])
        self.assertFalse(has_source(table, "a.pdf"))


class TestSources(StoreTestCase):
    def test_list_sources(self):
        store(self.table, [make_chunk("b.pdf", 0), make_chunk("b.pdf", 1)])
        store(self.table, [make_chunk("a.pdf", 0)])
        self.assertEqual(list_sources(self.table), ["a.pdf", "b.pdf"])

    def test_list_titles(self):
        store(self.table, [make_chunk("b.pdf", 0), make_chunk("b.pdf", 1)])

        self.assertEqual(list_titles(self.table), {"b.pdf": "Tiêu đề"})

    def test_empty_store_has_no_titles(self):
        self.assertEqual(list_titles(self.table), {})

    def test_empty_store_has_no_sources(self):
        self.assertEqual(list_sources(self.table), [])
        self.assertEqual(count_rows(self.table), 0)

    def test_source_chunks_are_whole_and_in_reading_order(self):
        chunks = [make_chunk("a.pdf", number) for number in (0, 2, 10)]
        store(self.table, chunks + [make_chunk("b.pdf", 0)])

        self.assertEqual(list_source_chunks(self.table, "a.pdf"), chunks)

    def test_missing_source_has_no_chunks(self):
        store(self.table, [make_chunk("a.pdf", 0)])
        self.assertEqual(list_source_chunks(self.table, "b.pdf"), [])

    def test_has_source(self):
        store(self.table, [make_chunk("a.pdf", 0)])
        self.assertTrue(has_source(self.table, "a.pdf"))
        self.assertFalse(has_source(self.table, "b.pdf"))


if __name__ == "__main__":
    unittest.main()
