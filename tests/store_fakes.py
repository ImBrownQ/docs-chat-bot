"""Fakes shared by the tests that need a chunk store: an in-memory Qdrant, a fake question embedder
and a fake keyword (sparse) embedder, so the tests need neither Docker, Ollama nor a model download."""
import collections
import warnings
import zlib

import httpx
from langchain_qdrant import SparseEmbeddings, SparseVector
from qdrant_client import QdrantClient

from ingestion.file_status import open_files
from ingestion.models import Chunk
from ingestion.qdrant import build_client
from ingestion.store import open_chunks, replace_source

DIMENSIONS = 4
# The in-memory Qdrant ignores payload indexes and warns each time a collection is created.
warnings.filterwarnings("ignore", message="Payload indexes have no effect")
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


class WordSparse(SparseEmbeddings):
    """One dimension per lower-cased word, valued by its count: enough to tell keyword matches apart."""
    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        counts = collections.Counter(text.lower().split())
        indices = []
        values = []
        for word, count in sorted(counts.items()):
            indices.append(zlib.crc32(word.encode()))
            values.append(float(count))
        return SparseVector(indices=indices, values=values)


class QuestionEmbedder:
    """Every question gets the same vector; chunk vectors are set when the chunks are stored."""
    model = "fake-embed"

    def __init__(self):
        self.calls = 0

    def embed_query(self, text):
        self.calls += 1
        return QUESTION_VECTOR


def memory_client():
    return QdrantClient(location=":memory:")


def memory_table(client=None):
    return open_chunks(client or memory_client(), WordSparse(), dimensions=DIMENSIONS)


def memory_files_table(client=None):
    return open_files(client or memory_client())


def refuse(request):
    raise httpx.ConnectError("refused", request=request)


def unreachable_store():
    """The chunks and files collections of a Qdrant server that is down."""
    client = build_client("http://qdrant.test:6333", transport=httpx.MockTransport(refuse))
    return open_chunks(client, WordSparse(), dimensions=DIMENSIONS), open_files(client)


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
    """Rank 0 is nearest to QUESTION_VECTOR (cosine); no two chunks tie."""
    return [float(rank), 1.0, 0.0, 0.0]


def stored_table():
    table = memory_table()
    chunks = []
    vectors = []
    for index, text in enumerate(TEXTS):
        chunks.append(make_chunk(index, text))
        vectors.append(vector_at_rank(index))
    replace_source(table, chunks, vectors)
    return table
