import os
import tempfile
import unittest

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from ingestion.chunking import embedding_text
from ingestion.errors import ServiceError
from ingestion.models import Chunk
from retrieval.rerank import RerankError, RerankRetriever, build_retriever, load_reranker
from retrieval.retriever import ChunkRetriever, chunk_to_document, document_to_chunk
from tests.store_fakes import QuestionEmbedder, stored_table

RUN_RERANK = os.environ.get("RUN_RERANK") == "1"
REAL_MODEL = "BAAI/bge-reranker-v2-m3-int8"


def make_chunk(number, title="Quy chế", heading=("Chương 1",), text=None):
    return Chunk(chunk_id=f"data/a.pdf#{number}", source="data/a.pdf", title=title, heading_path=heading,
                 text=text or f"đoạn {number}", pages=(1,), element_kinds=("paragraph",))


class FixedRetriever(BaseRetriever):
    documents: list

    def _get_relevant_documents(self, query, *, run_manager):
        return self.documents


class RecordingScorer:
    """Scores a passage by the number at its end; keeps the passages it was given."""
    def __init__(self):
        self.passages = []

    def rerank(self, query, passages):
        self.passages = list(passages)
        return [float(passage.rsplit(" ", 1)[-1]) for passage in self.passages]


class RerankRetrieverTest(unittest.TestCase):
    def test_keeps_the_best_scored_in_search_order(self):
        # The model is given the picked chunks in the search (RRF) order: in score order the 9B model answered
        # 16 of 24 changed eval questions right, but lost 5 exact-value ones (table, ledger, appendix code).
        documents = [chunk_to_document(make_chunk(number)) for number in [3, 9, 1, 7, 5, 8, 2]]
        retriever = RerankRetriever(base=FixedRetriever(documents=documents), scorer=RecordingScorer(), top_k=3)

        found = [document_to_chunk(document).chunk_id for document in retriever.invoke("câu hỏi")]

        self.assertEqual(found, ["data/a.pdf#9", "data/a.pdf#7", "data/a.pdf#8"])

    def test_scores_title_and_heading_with_the_text(self):
        # Scoring the bare text found 170/220 eval questions; with the title and heading, as embedded, 187/220.
        chunk = make_chunk(4, title="Thông báo bảo trì", heading=("Lịch",))
        scorer = RecordingScorer()

        RerankRetriever(base=FixedRetriever(documents=[chunk_to_document(chunk)]), scorer=scorer).invoke("x")

        self.assertEqual(scorer.passages, [embedding_text(chunk)])
        self.assertIn("Thông báo bảo trì", scorer.passages[0])

    def test_documents_keep_their_text_and_metadata(self):
        chunk = make_chunk(6)
        retriever = RerankRetriever(base=FixedRetriever(documents=[chunk_to_document(chunk)]), scorer=RecordingScorer())

        [document] = retriever.invoke("câu hỏi")

        self.assertEqual(document_to_chunk(document), chunk)

    def test_no_candidates_gives_no_documents(self):
        retriever = RerankRetriever(base=FixedRetriever(documents=[]), scorer=RecordingScorer())

        self.assertEqual(retriever.invoke("câu hỏi"), [])


class BuildRetrieverTest(unittest.TestCase):
    def test_without_model_searches_only(self):
        retriever = build_retriever(stored_table(), QuestionEmbedder(), rerank_model="")

        self.assertIsInstance(retriever, ChunkRetriever)
        self.assertEqual(retriever.top_k, 5)
        self.assertTrue(retriever.filter_by_document)

    def test_with_model_reranks_more_candidates(self):
        retriever = build_retriever(stored_table(), QuestionEmbedder(), rerank_model="some/model", candidates=10)

        self.assertIsInstance(retriever, RerankRetriever)
        self.assertEqual(retriever.base.top_k, 10)
        self.assertTrue(retriever.base.filter_by_document)
        self.assertEqual(retriever.top_k, 5)
        self.assertEqual(retriever.model_name, "some/model")


class LoadErrorTest(unittest.TestCase):
    def test_missing_model_without_network_says_how_to_fix(self):
        # The real fastembed path: an empty cache and no download allowed, as on a first run offline.
        with self.assertRaises(RerankError) as caught:
            load_reranker(REAL_MODEL, cache_dir=tempfile.mkdtemp(), local_files_only=True)

        self.assertIsInstance(caught.exception, ServiceError)
        self.assertIn(REAL_MODEL, str(caught.exception))
        self.assertIn("RERANK_MODEL=", caught.exception.hint)

    def test_error_reaches_the_question(self):
        retriever = RerankRetriever(base=FixedRetriever(documents=[chunk_to_document(make_chunk(1))]),
                                    model_name="no/such-model")

        with self.assertRaises(RerankError):
            retriever.invoke("câu hỏi")


@unittest.skipUnless(RUN_RERANK, "set RUN_RERANK=1 (loads the reranker model, downloads it the first time)")
class RealModelTest(unittest.TestCase):
    def test_right_passage_comes_first(self):
        cases = [
            ("Nhiệt độ kho lạnh số 3 là bao nhiêu?", "Kho lạnh số 3 giữ ở mức âm 18 độ C."),
            ("Ai phê duyệt đơn nghỉ phép?", "Trưởng phòng phê duyệt đơn nghỉ phép của nhân viên."),
            ("Giờ làm việc cốt lõi bắt đầu lúc mấy giờ?", "Giờ làm việc cốt lõi từ 9 giờ 30 đến 16 giờ."),
        ]
        others = [make_chunk(number, text=text) for number, (_question, text) in enumerate(cases)]
        documents = [chunk_to_document(chunk) for chunk in others]
        retriever = RerankRetriever(base=FixedRetriever(documents=documents), model_name=REAL_MODEL, top_k=1)

        for question, answer_text in cases:
            [best] = retriever.invoke(question)
            self.assertEqual(best.page_content, answer_text)


if __name__ == "__main__":
    unittest.main()
