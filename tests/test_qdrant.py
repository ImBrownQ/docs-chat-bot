import unittest

import httpx

from ingestion.errors import ServiceError
from ingestion.ollama import OllamaError
from ingestion.qdrant import QdrantError, build_client, qdrant_errors

BASE_URL = "http://qdrant.test:6333"


def client_with(handler):
    return build_client(BASE_URL, transport=httpx.MockTransport(handler))


def count_through(handler):
    with qdrant_errors():
        client_with(handler).count("chunks")


class TestQdrantErrors(unittest.TestCase):
    def test_connection_refused_says_how_to_start_it(self):
        def refuse(request):
            raise httpx.ConnectError("refused", request=request)

        with self.assertRaises(QdrantError) as caught:
            count_through(refuse)

        self.assertEqual(str(caught.exception), "Không kết nối được Qdrant.")
        self.assertEqual(caught.exception.hint, "docker compose up -d qdrant")

    def test_server_error_keeps_its_status(self):
        def broken(request):
            return httpx.Response(500, json={"status": {"error": "out of disk"}})

        with self.assertRaises(QdrantError) as caught:
            count_through(broken)

        self.assertIn("500", str(caught.exception))
        self.assertEqual(caught.exception.hint, "")

    def test_timeout_is_not_called_a_refused_connection(self):
        def slow(request):
            raise httpx.ReadTimeout("slow", request=request)

        with self.assertRaises(QdrantError) as caught:
            count_through(slow)

        self.assertNotEqual(str(caught.exception), "Không kết nối được Qdrant.")
        self.assertEqual(caught.exception.hint, "")

    def test_other_errors_pass_through(self):
        with self.assertRaises(ValueError):
            with qdrant_errors():
                raise ValueError("not from qdrant")


class TestServiceError(unittest.TestCase):
    def test_both_services_share_one_parent(self):
        self.assertTrue(issubclass(QdrantError, ServiceError))
        self.assertTrue(issubclass(OllamaError, ServiceError))
        self.assertEqual(OllamaError("x", hint="y").hint, "y")


if __name__ == "__main__":
    unittest.main()
