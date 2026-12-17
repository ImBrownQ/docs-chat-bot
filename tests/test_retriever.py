import tempfile
import unittest

from langchain_core.documents import Document

from ingestion.models import Chunk
from ingestion.store import open_table
from retrieval.retriever import ChunkRetriever, chunk_to_document, document_to_chunk
from retrieval.search import EmptyIndexError, search
from tests.test_search import DIMENSIONS, KEYWORD_INDEX, QuestionEmbedder, stored_table


def retriever_for(table):
    return ChunkRetriever(table=table, embedder=QuestionEmbedder())


def chunk_ids(documents):
    return [document_to_chunk(document).chunk_id for document in documents]


class ConversionTest(unittest.TestCase):
    def test_round_trip_keeps_every_field(self):
        chunk = Chunk(chunk_id="data/a.pdf#3", source="data/a.pdf", title="Tiêu đề", heading_path=(),
                      text="Bảng giá", pages=(2, 3), element_kinds=("table",))

        document = chunk_to_document(chunk)

        self.assertIsInstance(document, Document)
        self.assertEqual(document.page_content, "Bảng giá")
        self.assertEqual(document_to_chunk(document), chunk)


class ChunkRetrieverTest(unittest.TestCase):
    def test_returns_the_search_results_in_order(self):
        table = stored_table()
        embedder = QuestionEmbedder()
        retriever = ChunkRetriever(table=table, embedder=embedder, top_k=3)

        documents = retriever.invoke("QT-07")

        expected = search("QT-07", table, embedder, top_k=3)
        self.assertEqual([document_to_chunk(document) for document in documents], expected)
        self.assertEqual(chunk_ids(documents)[0], f"data/a.pdf#{KEYWORD_INDEX}")

    def test_mode_is_passed_to_search(self):
        retriever = ChunkRetriever(table=stored_table(), embedder=QuestionEmbedder(), top_k=3, mode="vector")

        documents = retriever.invoke("QT-07")

        self.assertEqual(chunk_ids(documents), ["data/a.pdf#0", "data/a.pdf#1", "data/a.pdf#2"])

    def test_empty_store_raises_empty_index_error_itself(self):
        table = open_table(tempfile.mkdtemp(), dimensions=DIMENSIONS)
        retriever = ChunkRetriever(table=table, embedder=QuestionEmbedder())

        with self.assertRaises(EmptyIndexError):
            retriever.invoke("câu hỏi")


if __name__ == "__main__":
    unittest.main()
