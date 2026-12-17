import json
import unittest

import httpx

from ingestion.embedding import EMBED_BATCH_SIZE, build_embedder, embed_in_batches
from ingestion.ollama import REQUEST_TIMEOUT, OllamaError

BASE_URL = "http://ollama.test"


def embedder_with(handler):
    return build_embedder(BASE_URL, transport=httpx.MockTransport(handler))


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

        vectors = embed_in_batches(embedder_with(handler), ["a", "b"])
        self.assertEqual(vectors, [[1.0], [2.0]])
        self.assertEqual(requests[0].url.path, "/api/embed")
        body = json.loads(requests[0].content)
        self.assertEqual(body["model"], "bge-m3")
        self.assertEqual(body["input"], ["a", "b"])

    def test_embed_batches(self):
        batch_sizes = []

        def handler(request):
            batch_sizes.append(len(json.loads(request.content)["input"]))
            return echo_lengths(request)

        texts = ["x" * size for size in range(1, 71)]
        vectors = embed_in_batches(embedder_with(handler), texts)
        self.assertEqual(batch_sizes, [EMBED_BATCH_SIZE, EMBED_BATCH_SIZE, 6])
        self.assertEqual(vectors, [[float(size)] for size in range(1, 71)])

    def test_empty_input_makes_no_request(self):
        requests = []

        def handler(request):
            requests.append(request)
            return echo_lengths(request)

        self.assertEqual(embed_in_batches(embedder_with(handler), []), [])
        self.assertEqual(requests, [])

    def test_query_is_one_vector(self):
        self.assertEqual(embedder_with(echo_lengths).embed_query("abc"), [3.0])

    def test_first_call_may_load_the_model_so_the_timeout_is_long(self):
        library_client = embedder_with(echo_lengths)._client
        self.assertEqual(library_client._client.timeout.read, REQUEST_TIMEOUT)


class TestErrors(unittest.TestCase):
    def test_connection_refused_raises_ollama_error(self):
        def handler(request):
            raise httpx.ConnectError("connection refused", request=request)

        with self.assertRaises(OllamaError) as caught:
            embed_in_batches(embedder_with(handler), ["a"])
        self.assertEqual(str(caught.exception), "Không kết nối được Ollama.")
        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_missing_model_raises_ollama_error(self):
        def handler(request):
            return httpx.Response(404, json={"error": "model 'bge-m3' not found"})

        with self.assertRaises(OllamaError) as caught:
            embed_in_batches(embedder_with(handler), ["a"])
        self.assertEqual(str(caught.exception), "Chưa có model bge-m3.")
        self.assertEqual(caught.exception.hint, "ollama pull bge-m3")


if __name__ == "__main__":
    unittest.main()
