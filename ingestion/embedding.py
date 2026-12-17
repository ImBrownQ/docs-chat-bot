"""Turn texts into vectors with an embedding model served by Ollama, through LangChain's OllamaEmbeddings."""
from langchain_ollama import OllamaEmbeddings

from ingestion.ollama import REQUEST_TIMEOUT, ollama_errors
from ingestion.settings import EMBED_MODEL, OLLAMA_URL

EMBED_BATCH_SIZE = 32


def build_embedder(url=OLLAMA_URL, transport=None):
    """transport is for tests: a fake httpx transport instead of the network."""
    return OllamaEmbeddings(
        model=EMBED_MODEL,
        base_url=url,
        client_kwargs={"timeout": REQUEST_TIMEOUT, "transport": transport},
    )


def embed_in_batches(embedder, texts):
    """embed_documents sends every text in one request; a long document is sent in batches instead."""
    vectors = []
    with ollama_errors(embedder.model):
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[start:start + EMBED_BATCH_SIZE]
            vectors.extend(embedder.embed_documents(batch))
    return vectors
