import json
import unittest

import httpx

from ingestion.embedding import EMBED_BATCH_SIZE, OllamaEmbedder, OllamaError

BASE_URL = "http://ollama.test"


def embedder_with(handler):
    client = httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(handler))
    return OllamaEmbedder(client)


def echo_lengths(request):
    """Answer each text with a one-number vector: its length."""
    texts = json.loads(request.content)["input"]
    return httpx.Response(200, json={"embeddings": [[float(len(text))] for text in texts]})


class TestEmbed(unittest.TestCase):
    def test_embed_sends_model_and_texts(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"embeddings": [[1.0], [2.0]]})

        vectors = embedder_with(handler).embed(["a", "b"])
        self.assertEqual(vectors, [[1.0], [2.0]])
        self.assertEqual(requests[0].url.path, "/api/embed")
        self.assertEqual(json.loads(requests[0].content), {"model": "bge-m3", "input": ["a", "b"]})

    def test_embed_batches(self):
        batch_sizes = []

        def handler(request):
            batch_sizes.append(len(json.loads(request.content)["input"]))
            return echo_lengths(request)

        texts = ["x" * size for size in range(1, 71)]
        vectors = embedder_with(handler).embed(texts)
        self.assertEqual(batch_sizes, [EMBED_BATCH_SIZE, EMBED_BATCH_SIZE, 6])
        self.assertEqual(vectors, [[float(size)] for size in range(1, 71)])

    def test_empty_input_makes_no_request(self):
        requests = []

        def handler(request):
            requests.append(request)
            return echo_lengths(request)

        self.assertEqual(embedder_with(handler).embed([]), [])
        self.assertEqual(requests, [])


class TestErrors(unittest.TestCase):
    def test_connection_refused_raises_ollama_error(self):
        def handler(request):
            raise httpx.ConnectError("connection refused", request=request)

        with self.assertRaises(OllamaError) as caught:
            embedder_with(handler).embed(["a"])
        self.assertEqual(str(caught.exception), "Không kết nối được Ollama.")
        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_missing_model_raises_ollama_error(self):
        def handler(request):
            return httpx.Response(404, json={"error": "model 'bge-m3' not found"})

        with self.assertRaises(OllamaError) as caught:
            embedder_with(handler).embed(["a"])
        self.assertEqual(str(caught.exception), "Chưa có model bge-m3.")
        self.assertEqual(caught.exception.hint, "ollama pull bge-m3")

    def test_server_error_raises_ollama_error_with_its_message(self):
        def handler(request):
            return httpx.Response(500, json={"error": "out of memory"})

        with self.assertRaises(OllamaError) as caught:
            embedder_with(handler).embed(["a"])
        self.assertIn("out of memory", str(caught.exception))
        self.assertEqual(caught.exception.hint, "")


if __name__ == "__main__":
    unittest.main()
