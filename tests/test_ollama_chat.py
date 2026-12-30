import json
import unittest

import httpx

from generation.ollama_chat import build_chat
from generation.prompt import build_messages
from ingestion.ollama import REQUEST_TIMEOUT
from tests.test_citations import labelled_chunk

BASE_URL = "http://ollama.test"
MESSAGES = [{"role": "user", "content": "chào"}]


def chat_with(handler, model="chat-model"):
    return build_chat(BASE_URL, model=model, transport=httpx.MockTransport(handler))


def reply(text):
    """ChatOllama streams: the answer is lines of JSON, the last one marked done."""
    lines = [
        {"message": {"role": "assistant", "content": text}, "done": False},
        {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
    ]
    body = "\n".join(json.dumps(line) for line in lines)
    return httpx.Response(200, content=body.encode())


class ChatTest(unittest.TestCase):
    def test_found_chunks_reach_ollama_as_a_tool_result(self):
        # ChatOllama drops the call id, so the request itself is checked, not only the messages
        sent = []

        def handler(request):
            sent.append(json.loads(request.content))
            return reply("ok [1]")

        chat_with(handler).invoke(build_messages("Hỏi gì?", [labelled_chunk(text="đoạn một")]))

        _, question, call, result = sent[0]["messages"]
        self.assertEqual(question["content"], "Câu hỏi: Hỏi gì?")
        self.assertEqual(call["tool_calls"][0]["function"],
                         {"name": "search_documents", "arguments": {"query": "Hỏi gì?"}})
        self.assertEqual(result["role"], "tool")
        self.assertIn("đoạn một", result["content"])

    def test_request_body(self):
        requests = []

        def handler(request):
            requests.append(request)
            return reply("ok")

        chat_with(handler).invoke(MESSAGES)

        self.assertEqual(requests[0].url.path, "/api/chat")
        body = json.loads(requests[0].content)
        self.assertEqual(body["model"], "chat-model")
        self.assertEqual(body["messages"], MESSAGES)
        self.assertIs(body["think"], False)
        self.assertEqual(body["options"], {"num_ctx": 8192, "temperature": 0})
        self.assertEqual(body["keep_alive"], "10m")

    def test_returns_message_content(self):
        answer = chat_with(lambda request: reply("Trả lời [1].")).invoke(MESSAGES)

        self.assertEqual(answer.content, "Trả lời [1].")

    def test_first_call_may_load_the_model_so_the_timeout_is_long(self):
        library_client = chat_with(lambda request: reply("ok"))._client
        self.assertEqual(library_client._client.timeout.read, REQUEST_TIMEOUT)


if __name__ == "__main__":
    unittest.main()
