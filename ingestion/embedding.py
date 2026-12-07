"""Turn texts into vectors with an embedding model served by Ollama."""
import httpx

from ingestion.settings import EMBED_MODEL, OLLAMA_URL

EMBED_BATCH_SIZE = 32
EMBED_PATH = "/api/embed"
NOT_FOUND = 404


class OllamaError(Exception):
    """Ollama could not embed. The message always says how to fix it."""


def ollama_client(url=OLLAMA_URL, timeout=300):
    """The first call loads the model into memory, so allow it time."""
    return httpx.Client(base_url=url, timeout=timeout)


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
        try:
            response = self.client.post(EMBED_PATH, json=body)
        except httpx.ConnectError as error:
            raise OllamaError(f"Cannot reach Ollama at {self.client.base_url}: start it with `ollama serve`") from error
        if response.status_code == NOT_FOUND:
            raise OllamaError(f"Model {self.model} is missing: run `ollama pull {self.model}`")
        if response.is_error:
            raise OllamaError(f"Ollama answered {response.status_code}: {response.text}")
        return response.json()["embeddings"]
