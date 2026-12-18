"""The store on the real Qdrant server with the real BM25 model: Vietnamese keywords keep their tones.

Off by default (needs `docker compose up -d qdrant`; the first run downloads Qdrant/bm25). Run:
    RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v
"""
import os
import unittest
import uuid

from ingestion.embedding import build_sparse_embedder
from ingestion.qdrant import build_client
from ingestion.store import list_sources, open_chunks, replace_source
from retrieval.retriever import ChunkRetriever, document_to_chunk
from tests.store_fakes import DIMENSIONS, QuestionEmbedder, make_chunk, vector_at_rank

RUN_QDRANT = os.environ.get("RUN_QDRANT") == "1"
TEXTS = ["Cái bàn gỗ trong phòng họp.", "Ban giám đốc duyệt kế hoạch.", "Giá bán lẻ tăng 5 phần trăm."]


@unittest.skipUnless(RUN_QDRANT, "set RUN_QDRANT=1 and start Qdrant")
class LiveStoreTest(unittest.TestCase):
    def setUp(self):
        self.client = build_client()
        self.table = open_chunks(self.client, build_sparse_embedder(), prefix=f"test_{uuid.uuid4().hex}_",
                                 dimensions=DIMENSIONS)
        self.addCleanup(self.client.delete_collection, self.table.name)
        chunks = [make_chunk(index, text) for index, text in enumerate(TEXTS)]
        # the question vector is nearest to chunk 0, so only the keyword side can lift another chunk
        replace_source(self.table, chunks, [vector_at_rank(index) for index in range(len(TEXTS))])

    def first_text(self, question):
        # top_k=1 would tie: the top of each side gets the same RRF score, whichever side it comes from
        retriever = ChunkRetriever(table=self.table, embedder=QuestionEmbedder(), top_k=3)
        return document_to_chunk(retriever.invoke(question)[0]).text

    def test_tones_tell_words_apart(self):
        self.assertEqual(self.first_text("ban giám đốc"), TEXTS[1])
        self.assertEqual(self.first_text("giá bán"), TEXTS[2])

    def test_question_of_punctuation_only_still_returns_chunks(self):
        # real BM25 drops punctuation: the keyword vector is empty, only the dense side answers
        retriever = ChunkRetriever(table=self.table, embedder=QuestionEmbedder(), top_k=3)

        self.assertEqual(len(retriever.invoke("?!")), 3)

    def test_sources_are_listed(self):
        self.assertEqual(list_sources(self.table), ["data/a.pdf"])


if __name__ == "__main__":
    unittest.main()
