import unittest

import httpx
from langchain_core.documents import Document

from ingestion.models import Chunk
from ingestion.ollama import OllamaError
from ingestion.qdrant import QdrantError, build_client
from ingestion.store import Collection
from retrieval.retriever import (RRF_K, ChunkRetriever, EmptyIndexError, chunk_to_document, document_to_chunk,
                                 reciprocal_rank_fusion)
from tests.store_fakes import KEYWORD_INDEX, QuestionEmbedder, WordSparse, memory_table, stored_table


def retriever_for(table):
    return ChunkRetriever(table=table, embedder=QuestionEmbedder())


def chunk_ids(documents):
    return [document_to_chunk(document).chunk_id for document in documents]


def refuse_connection(text):
    """What the ollama library raises when the server is down (plain request)."""
    raise ConnectionError("Failed to connect to Ollama.")


def refuse(request):
    raise httpx.ConnectError("refused", request=request)


class ConversionTest(unittest.TestCase):
    def test_round_trip_keeps_every_field(self):
        chunk = Chunk(chunk_id="data/a.pdf#3", source="data/a.pdf", title="Tiêu đề", heading_path=(),
                      text="Bảng giá", pages=(2, 3), element_kinds=("table",))

        document = chunk_to_document(chunk)

        self.assertIsInstance(document, Document)
        self.assertEqual(document.page_content, "Bảng giá")
        self.assertEqual(document_to_chunk(document), chunk)


def document(chunk_id):
    return Document(page_content=chunk_id, metadata={"chunk_id": chunk_id})


def ids(documents):
    return [document.metadata["chunk_id"] for document in documents]


class FusionTest(unittest.TestCase):
    def test_k_is_the_one_the_lancedb_search_used(self):
        # Qdrant 1.15's own RRF fixes k at 2: 175/220 questions found against 182/220 with 60
        self.assertEqual(RRF_K, 60)

    def test_found_by_both_sides_comes_first(self):
        dense = [document("a"), document("b"), document("c")]
        sparse = [document("c"), document("d")]

        self.assertEqual(ids(reciprocal_rank_fusion([dense, sparse], top_k=4)), ["c", "a", "b", "d"])

    def test_tie_keeps_the_dense_side_first(self):
        fused = reciprocal_rank_fusion([[document("a")], [document("b")]], top_k=2)

        self.assertEqual(ids(fused), ["a", "b"])

    def test_top_k_cuts_the_list(self):
        self.assertEqual(len(reciprocal_rank_fusion([[document("a"), document("b")], []], top_k=1)), 1)


class ChunkRetrieverTest(unittest.TestCase):
    def test_returns_top_k_documents_that_turn_back_into_chunks(self):
        documents = ChunkRetriever(table=stored_table(), embedder=QuestionEmbedder(), top_k=3).invoke("câu hỏi")

        self.assertEqual(len(documents), 3)
        self.assertIsInstance(document_to_chunk(documents[0]), Chunk)

    def test_without_a_keyword_match_the_nearest_vector_comes_first(self):
        documents = ChunkRetriever(table=stored_table(), embedder=QuestionEmbedder(), top_k=3).invoke("câu hỏi")

        self.assertEqual(chunk_ids(documents)[0], "data/a.pdf#0")

    def test_hybrid_puts_exact_keyword_first(self):
        # the keyword chunk is only third by vector, so the keyword side is what lifts it
        documents = ChunkRetriever(table=stored_table(), embedder=QuestionEmbedder(), top_k=3).invoke("QT-07")

        self.assertEqual(chunk_ids(documents)[0], f"data/a.pdf#{KEYWORD_INDEX}")

    def test_question_of_punctuation_only_still_returns_chunks(self):
        documents = ChunkRetriever(table=stored_table(), embedder=QuestionEmbedder(), top_k=3).invoke("?!")

        self.assertEqual(len(documents), 3)

    def test_empty_store_raises_before_embedding(self):
        embedder = QuestionEmbedder()

        with self.assertRaises(EmptyIndexError) as caught:
            ChunkRetriever(table=memory_table(), embedder=embedder).invoke("câu hỏi")

        self.assertEqual(str(caught.exception), "Chưa có tài liệu nào để hỏi.")
        self.assertEqual(caught.exception.hint, "python -m ingestion.index")
        self.assertEqual(embedder.calls, 0)

    def test_ollama_down_while_embedding_the_question_raises_ollama_error(self):
        embedder = QuestionEmbedder()
        embedder.embed_query = refuse_connection

        with self.assertRaises(OllamaError) as caught:
            ChunkRetriever(table=stored_table(), embedder=embedder).invoke("câu hỏi")

        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_qdrant_down_raises_qdrant_error(self):
        client = build_client("http://qdrant.test:6333", transport=httpx.MockTransport(refuse))
        table = Collection(client=client, name="chunks", sparse_embedder=WordSparse(), dimensions=4)

        with self.assertRaises(QdrantError) as caught:
            ChunkRetriever(table=table, embedder=QuestionEmbedder()).invoke("câu hỏi")

        self.assertEqual(caught.exception.hint, "docker compose up -d qdrant")


if __name__ == "__main__":
    unittest.main()
