import tempfile
import unittest

from ingestion.models import Chunk
from ingestion.ollama import OllamaError
from ingestion.store import open_table, replace_source
from retrieval.search import EmptyIndexError, fts_safe, search

DIMENSIONS = 4
QUESTION_VECTOR = [0.0, 1.0, 0.0, 0.0]
TEXTS = [
    "Nhân viên làm việc tại nhà hai ngày mỗi tuần.",
    "Quản lý duyệt lịch làm việc trong năm ngày.",
    "Quy trình QT-07 về bàn giao thiết bị.",
    "Phụ cấp điện thoại được trả hằng tháng.",
    "Báo cáo sự cố gửi phòng hành chính.",
    "Hợp đồng vệ sinh kho có hiệu lực một năm.",
]
KEYWORD_INDEX = 2


class QuestionEmbedder:
    """Every question gets the same vector; chunk vectors are set when the chunks are stored."""
    model = "fake-embed"

    def __init__(self):
        self.calls = 0

    def embed_query(self, text):
        self.calls += 1
        return QUESTION_VECTOR


def refuse_connection(text):
    """What the ollama library raises when the server is down."""
    raise ConnectionError("Failed to connect to Ollama.")


def make_chunk(index, text):
    return Chunk(
        chunk_id=f"data/a.pdf#{index}",
        source="data/a.pdf",
        title="Tiêu đề",
        heading_path=("Chương 1",),
        text=text,
        pages=(1,),
        element_kinds=("paragraph",),
    )


def vector_at_rank(rank):
    """Rank 0 is nearest to QUESTION_VECTOR; distance grows with the rank, so no two chunks tie."""
    return [float(rank), 1.0, 0.0, 0.0]


def stored_table():
    table = open_table(tempfile.mkdtemp(), dimensions=DIMENSIONS)
    chunks = []
    vectors = []
    for index, text in enumerate(TEXTS):
        chunks.append(make_chunk(index, text))
        vectors.append(vector_at_rank(index))
    replace_source(table, chunks, vectors)
    return table


def chunk_ids(chunks):
    return [chunk.chunk_id for chunk in chunks]


class FtsSafeTest(unittest.TestCase):
    def test_keeps_vietnamese_words_only(self):
        self.assertEqual(fts_safe('bán "hàng":').split(), ["bán", "hàng"])

    def test_keeps_spaces_so_punctuation_only_is_not_empty(self):
        self.assertEqual(fts_safe("?!"), "  ")


class SearchTest(unittest.TestCase):
    def test_vector_mode_returns_top_k_nearest_chunks(self):
        chunks = search("câu hỏi", stored_table(), QuestionEmbedder(), top_k=3, mode="vector")

        self.assertEqual(chunk_ids(chunks), ["data/a.pdf#0", "data/a.pdf#1", "data/a.pdf#2"])
        self.assertIsInstance(chunks[0], Chunk)

    def test_hybrid_puts_exact_keyword_first(self):
        table = stored_table()
        embedder = QuestionEmbedder()

        vector_only = search("QT-07", table, embedder, top_k=3, mode="vector")
        hybrid = search("QT-07", table, embedder, top_k=3)

        self.assertNotEqual(vector_only[0].chunk_id, f"data/a.pdf#{KEYWORD_INDEX}")
        self.assertEqual(hybrid[0].chunk_id, f"data/a.pdf#{KEYWORD_INDEX}")

    def test_question_wrapped_in_quotes_does_not_raise(self):
        chunks = search('"QT-07"', stored_table(), QuestionEmbedder(), top_k=3)

        self.assertEqual(chunks[0].chunk_id, f"data/a.pdf#{KEYWORD_INDEX}")

    def test_question_of_punctuation_only_falls_back_to_vector(self):
        chunks = search("?!", stored_table(), QuestionEmbedder(), top_k=3)

        self.assertEqual(len(chunks), 3)

    def test_empty_table_raises_before_embedding(self):
        table = open_table(tempfile.mkdtemp(), dimensions=DIMENSIONS)
        embedder = QuestionEmbedder()

        with self.assertRaises(EmptyIndexError) as caught:
            search("câu hỏi", table, embedder)

        self.assertEqual(str(caught.exception), "Chưa có tài liệu nào để hỏi.")
        self.assertEqual(caught.exception.hint, "python -m ingestion.index")
        self.assertEqual(embedder.calls, 0)

    def test_ollama_down_while_embedding_the_question_raises_ollama_error(self):
        embedder = QuestionEmbedder()
        embedder.embed_query = refuse_connection

        with self.assertRaises(OllamaError) as caught:
            search("câu hỏi", stored_table(), embedder)

        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            search("câu hỏi", stored_table(), QuestionEmbedder(), mode="fts")


if __name__ == "__main__":
    unittest.main()
