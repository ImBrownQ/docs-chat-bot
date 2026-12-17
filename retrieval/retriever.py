"""The search as a LangChain retriever, so LangChain retrievers (rerank, multi-query) can wrap it."""
from typing import Any

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from ingestion.models import Chunk
from retrieval.search import HYBRID, TOP_K, search


def chunk_to_document(chunk):
    """Metadata holds plain values, not the Chunk object, so a store can save and return it."""
    metadata = {
        "chunk_id": chunk.chunk_id,
        "source": chunk.source,
        "title": chunk.title,
        "heading_path": list(chunk.heading_path),
        "pages": list(chunk.pages),
        "element_kinds": list(chunk.element_kinds),
    }
    return Document(page_content=chunk.text, metadata=metadata)


def document_to_chunk(document):
    metadata = document.metadata
    return Chunk(
        chunk_id=metadata["chunk_id"],
        source=metadata["source"],
        title=metadata["title"],
        heading_path=tuple(metadata["heading_path"]),
        text=document.page_content,
        pages=tuple(metadata["pages"]),
        element_kinds=tuple(metadata["element_kinds"]),
    )


class ChunkRetriever(BaseRetriever):
    table: Any
    embedder: Any
    top_k: int = TOP_K
    mode: str = HYBRID

    def _get_relevant_documents(self, query, *, run_manager):
        chunks = search(query, self.table, self.embedder, top_k=self.top_k, mode=self.mode)
        return [chunk_to_document(chunk) for chunk in chunks]
