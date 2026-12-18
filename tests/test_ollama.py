import unittest

import httpx
import ollama

from generation.ollama_chat import build_chat
from ingestion.ollama import OllamaError, model_digest, ollama_errors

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


def library_client(handler):
    """The ollama library client LangChain uses, over a fake transport: errors come from the real library."""
    return ollama.Client(host=BASE_URL, transport=httpx.MockTransport(handler))


def embed_through(handler, model="bge-m3"):
    with ollama_errors(model):
        library_client(handler).embed(model, ["a"])


def chat_through(handler, model="chat-model"):
    """ChatOllama streams, and the library's stream path does not turn httpx errors into ConnectionError."""
    with ollama_errors(model):
        build_chat(BASE_URL, model=model, transport=httpx.MockTransport(handler)).invoke([("user", "a")])


class TestOllamaErrors(unittest.TestCase):
    def test_connection_refused_says_how_to_start_it(self):
        def refuse(request):
            raise httpx.ConnectError("refused", request=request)

        with self.assertRaises(OllamaError) as caught:
            embed_through(refuse)

        self.assertEqual(str(caught.exception), "Không kết nối được Ollama.")
        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_connection_refused_while_chatting_says_how_to_start_it(self):
        def refuse(request):
            raise httpx.ConnectError("refused", request=request)

        with self.assertRaises(OllamaError) as caught:
            chat_through(refuse)

        self.assertEqual(str(caught.exception), "Không kết nối được Ollama.")
        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_missing_model_says_how_to_pull_it(self):
        def not_found(request):
            return httpx.Response(404, json={"error": "model 'qwen-test' not found"})

        with self.assertRaises(OllamaError) as caught:
            embed_through(not_found, model="qwen-test")

        self.assertEqual(str(caught.exception), "Chưa có model qwen-test.")
        self.assertEqual(caught.exception.hint, "ollama pull qwen-test")

    def test_server_error_keeps_its_message(self):
        def broken(request):
            return httpx.Response(500, json={"error": "out of memory"})

        with self.assertRaises(OllamaError) as caught:
            embed_through(broken)

        self.assertIn("500", str(caught.exception))
        self.assertIn("out of memory", str(caught.exception))
        self.assertEqual(caught.exception.hint, "")

    def test_other_errors_pass_through(self):
        with self.assertRaises(ValueError):
            with ollama_errors("bge-m3"):
                raise ValueError("not from ollama")


if __name__ == "__main__":
    unittest.main()
