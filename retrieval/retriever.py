"""Find the chunks for a question: dense vectors and BM25 keywords searched in Qdrant, merged by RRF,
as a LangChain retriever, so LangChain retrievers (rerank, multi-query) can wrap it."""
from typing import Any

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_qdrant import QdrantVectorStore, RetrievalMode
from qdrant_client import models

from ingestion.ollama import ollama_errors
from ingestion.qdrant import qdrant_errors
from ingestion.store import DENSE, SPARSE, chunk_metadata, count_rows, list_titles, metadata_to_chunk, source_condition
from retrieval.document_filter import quoted_source

TOP_K = 5
# Qdrant 1.15 merges with k = 2, fixed: 175/220 eval questions found, against 182/220 with the k = 60
# the LanceDB search used. So each side is searched on its own and merged here.
RRF_K = 60
# Shown to users as is: no command here; the ask CLI adds the indexing hint for the terminal.
EMPTY_INDEX_MESSAGE = "Chưa có tài liệu nào để hỏi."
INDEX_COMMAND = "python -m ingestion.index"


class EmptyIndexError(Exception):
    """An empty store is not 'no answer in the documents': nothing has been indexed yet.
    Like OllamaError, the command that fixes it is in hint, printed by the CLIs only."""
    def __init__(self):
        super().__init__(EMPTY_INDEX_MESSAGE)
        self.hint = INDEX_COMMAND


def chunk_to_document(chunk):
    return Document(page_content=chunk.text, metadata=chunk_metadata(chunk))


def document_to_chunk(document):
    return metadata_to_chunk(document.page_content, document.metadata)


def reciprocal_rank_fusion(rankings, top_k, k=RRF_K):
    """Score each document 1 / (k + rank) in every ranking it appears in; a tie keeps the earlier ranking's order."""
    scores: dict[str, float] = {}
    documents: dict[str, Document] = {}
    for ranking in rankings:
        for rank, document in enumerate(ranking, start=1):
            chunk_id = document.metadata["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            documents.setdefault(chunk_id, document)
    best_first = sorted(scores, key=scores.__getitem__, reverse=True)      # sorted() is stable: ties keep their order
    return [documents[chunk_id] for chunk_id in best_first[:top_k]]


def side_store(table, embedder, mode):
    return QdrantVectorStore(
        client=table.client,
        collection_name=table.name,
        embedding=embedder,
        sparse_embedding=table.sparse_embedder,
        retrieval_mode=mode,
        vector_name=DENSE,
        sparse_vector_name=SPARSE,
        validate_collection_config=False,       # it would embed a dummy text through Ollama on every build
    )


class ChunkRetriever(BaseRetriever):
    table: Any          # the chunks Collection of ingestion.store
    embedder: Any
    top_k: int = TOP_K
    filter_by_document: bool = False    # a question quoting one file's name also searches inside that file

    def document_filter(self, query):
        if not self.filter_by_document:
            return None
        # ponytail: reads every title per question (208 points: ms); cache it if the store grows large
        with qdrant_errors():
            source = quoted_source(query, list_titles(self.table))
        if source is None:
            return None
        return models.Filter(must=[source_condition(source)])

    def _get_relevant_documents(self, query, *, run_manager):
        # An empty collection returns [], so the check is explicit, and done before calling Ollama.
        if count_rows(self.table) == 0:
            raise EmptyIndexError()
        dense_store = side_store(self.table, self.embedder, RetrievalMode.DENSE)
        sparse_store = side_store(self.table, self.embedder, RetrievalMode.SPARSE)
        # Embedding the question calls Ollama, the search calls Qdrant: each error says which one failed.
        # top_k candidates per side before merging, as the LanceDB search did.
        query_filter = self.document_filter(query)
        with ollama_errors(self.embedder.model), qdrant_errors():
            rankings = [dense_store.similarity_search(query, k=self.top_k),
                        sparse_store.similarity_search(query, k=self.top_k)]
            # Fused with, not instead of, the search over every file: a quote naming the wrong file (a section
            # titled like another file) or a second file named without quotes still has its chunks found.
            if query_filter is not None:
                rankings.append(dense_store.similarity_search(query, k=self.top_k, filter=query_filter))
                rankings.append(sparse_store.similarity_search(query, k=self.top_k, filter=query_filter))
        return reciprocal_rank_fusion(rankings, self.top_k)
