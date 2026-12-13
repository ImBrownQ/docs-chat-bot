"""Turn texts into vectors with an embedding model served by Ollama."""
from ingestion.ollama import OllamaError, ollama_client, post_json  # noqa: F401  (indexing imports them from here)
from ingestion.settings import EMBED_MODEL

EMBED_BATCH_SIZE = 32
EMBED_PATH = "/api/embed"


class OllamaEmbedder:
    def __init__(self, client, model=EMBED_MODEL):
        self.client = client
        self.model = model

    def embed(self, texts):
        vectors = []
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[start:start + EMBED_BATCH_SIZE]
            vectors.extend(self.embed_batch(batch))
        return vectors

    def embed_batch(self, texts):
        body = {"model": self.model, "input": texts}
        return post_json(self.client, EMBED_PATH, body)["embeddings"]
