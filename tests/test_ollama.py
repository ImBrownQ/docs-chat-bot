import unittest

import httpx

from ingestion.ollama import OllamaError, model_digest

BASE_URL = "http://ollama.test"
TAGS = {"models": [{"name": "bge-m3:latest", "digest": "abc123"}, {"name": "qwen3.5:9b-mlx", "digest": "def456"}]}


def client_with(handler):
    return httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(handler))


def answer_tags(request):
    return httpx.Response(200, json=TAGS)


class TestModelDigest(unittest.TestCase):
    def test_name_without_tag_means_latest(self):
        self.assertEqual(model_digest(client_with(answer_tags), "bge-m3"), "abc123")

    def test_full_name(self):
        self.assertEqual(model_digest(client_with(answer_tags), "qwen3.5:9b-mlx"), "def456")

    def test_missing_model_says_how_to_pull_it(self):
        with self.assertRaises(OllamaError) as caught:
            model_digest(client_with(answer_tags), "khong-co")

        self.assertEqual(str(caught.exception), "Chưa có model khong-co.")
        self.assertEqual(caught.exception.hint, "ollama pull khong-co")

    def test_ollama_down_says_how_to_start_it(self):
        def refuse(request):
            raise httpx.ConnectError("refused")

        with self.assertRaises(OllamaError) as caught:
            model_digest(client_with(refuse), "bge-m3")

        self.assertEqual(caught.exception.hint, "ollama serve")


if __name__ == "__main__":
    unittest.main()
