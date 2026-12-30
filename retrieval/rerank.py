"""Re-rank the search results with a cross-encoder: it reads the question and each chunk together.

Not LangChain's CrossEncoderReranker: that one scores page_content, the bare chunk text, and found 170/220
eval questions; scoring the text with its document title and heading, as it was embedded, found 187/220."""
import functools
from typing import Any

from fastembed.rerank.cross_encoder import TextCrossEncoder
from langchain_core.retrievers import BaseRetriever

from ingestion.chunking import embedding_text
from ingestion.errors import ServiceError
from ingestion.settings import RERANK_CANDIDATES, RERANK_MODEL, SPARSE_CACHE
from retrieval.retriever import TOP_K, ChunkRetriever, document_to_chunk

TURN_OFF_HINT = "Cần mạng ở lần chạy đầu để tải model re-rank; hoặc tắt re-rank: RERANK_MODEL="
SCORE_MARGIN = 5.0
GOOD_SCORE = -2.0
SCORE_FLOOR = -7.0
RERANK_BATCH_SIZE = 1


def select_documents(candidates, scores, top_k):
    best_first = sorted(range(len(candidates)), key=scores.__getitem__, reverse=True)
    # The best top_k, given in the search (RRF) order: in score order the model lost exact-value answers.
    picked = best_first[:top_k]
    if not picked:
        return []
    # Reading the prompt is most of the answer time: measured 30/12/2026, this keeps the evidence of
    # 216 of 216 eval questions and 47 of 47 unseen questions that had it, with about a third less chunk
    # text; thresholds fit the default RERANK_MODEL scale, measure again when changing the model.
    best_index = picked[0]
    best_score = scores[best_index]
    threshold = max(min(best_score - SCORE_MARGIN, GOOD_SCORE), SCORE_FLOOR)
    kept = []
    for index in picked:
        if index == best_index or scores[index] >= threshold:
            kept.append(index)
    kept.sort()
    return [candidates[index] for index in kept]


class RerankError(ServiceError):
    pass


@functools.cache
def load_reranker(model_name, cache_dir=SPARSE_CACHE, local_files_only=False):
    """Loaded once per process: about 1 s from the cache, the first time a 0.57 GB download."""
    try:
        return TextCrossEncoder(model_name, cache_dir=cache_dir, local_files_only=local_files_only)
    except ValueError as error:          # fastembed: "Could not load model … from any source"
        raise RerankError(f"Không tải được model re-rank {model_name}.", hint=TURN_OFF_HINT) from error


class RerankRetriever(BaseRetriever):
    base: Any               # gives the candidates, e.g. a ChunkRetriever with more than top_k results
    scorer: Any = None      # has rerank(question, passages, batch_size=...) -> scores
    model_name: str = RERANK_MODEL
    top_k: int = TOP_K

    def _get_relevant_documents(self, query, *, run_manager):
        candidates = self.base.invoke(query, config={"callbacks": run_manager.get_child()})
        if not candidates:
            return []
        scorer = self.scorer or load_reranker(self.model_name)
        passages = [embedding_text(document_to_chunk(document)) for document in candidates]
        # A batch is padded to its longest passage: one at a time takes 0.75 s instead of 1.15 s for 10
        # passages, and with this int8 model a score no longer depends on the other passages.
        scores = list(scorer.rerank(query, passages, batch_size=RERANK_BATCH_SIZE))
        return select_documents(candidates, scores, self.top_k)


def build_retriever(table, embedder, rerank_model=RERANK_MODEL, candidates=RERANK_CANDIDATES):
    """The retriever every entry point uses: search only, or search then re-rank when a model is set."""
    if not rerank_model:
        return ChunkRetriever(table=table, embedder=embedder, filter_by_document=True)
    search = ChunkRetriever(table=table, embedder=embedder, top_k=candidates, filter_by_document=True)
    return RerankRetriever(base=search, model_name=rerank_model)
