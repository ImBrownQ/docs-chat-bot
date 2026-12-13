import json
import unittest

import httpx

from generation.ollama_chat import OllamaChat
from ingestion.ollama import OllamaError

BASE_URL = "http://ollama.test"
MESSAGES = [{"role": "user", "content": "chào"}]


def chat_with(handler, model="chat-model"):
    client = httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(handler))
    return OllamaChat(client, model=model)


def reply(text):
    return httpx.Response(200, json={"message": {"role": "assistant", "content": text}, "done": True})


class CompleteTest(unittest.TestCase):
    def test_request_body(self):
        requests = []

        def handler(request):
            requests.append(request)
            return reply("ok")

        chat_with(handler).complete(MESSAGES)

        self.assertEqual(requests[0].url.path, "/api/chat")
        body = json.loads(requests[0].content)
        self.assertEqual(body["model"], "chat-model")
        self.assertEqual(body["messages"], MESSAGES)
        self.assertIs(body["stream"], False)
        self.assertIs(body["think"], False)
        self.assertEqual(body["options"], {"num_ctx": 8192, "temperature": 0})
        self.assertEqual(body["keep_alive"], "10m")

    def test_returns_message_content(self):
        self.assertEqual(chat_with(lambda request: reply("Trả lời [1].")).complete(MESSAGES), "Trả lời [1].")

    def test_connection_error_raises_ollama_error_with_hint(self):
        def handler(request):
            raise httpx.ConnectError("connection refused", request=request)

        with self.assertRaises(OllamaError) as caught:
            chat_with(handler).complete(MESSAGES)

        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_missing_model_names_the_chat_model(self):
        def handler(request):
            return httpx.Response(404, json={"error": "model not found"})

        with self.assertRaises(OllamaError) as caught:
            chat_with(handler, model="qwen-test").complete(MESSAGES)

        self.assertEqual(str(caught.exception), "Chưa có model qwen-test.")
        self.assertEqual(caught.exception.hint, "ollama pull qwen-test")


if __name__ == "__main__":
    unittest.main()
