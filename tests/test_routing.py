import unittest

from generation.routing import (
    ROUTE_SYSTEM_PROMPT,
    SMALL_TALK_LABEL,
    SMALL_TALK_SYSTEM_PROMPT,
    is_small_talk,
    small_talk_reply,
)
from ingestion.ollama import OllamaError
from tests.test_ask import FailingChat
from tests.test_generation_rewrite import RecordingChat


class IsSmallTalkTest(unittest.TestCase):
    def test_chat_is_small_talk(self):
        chat = RecordingChat(["CHAT"])

        self.assertTrue(is_small_talk("hi", chat))

    def test_chat_surrounded_by_whitespace_is_small_talk(self):
        chat = RecordingChat(["  CHAT\n"])

        self.assertTrue(is_small_talk("hi", chat))

    def test_search_is_not_small_talk(self):
        chat = RecordingChat(["SEARCH"])

        self.assertFalse(is_small_talk("Tiền thuê căn A-1205 là bao nhiêu?", chat))

    def test_empty_reply_is_not_small_talk(self):
        chat = RecordingChat([""])

        self.assertFalse(is_small_talk("hi", chat))

    def test_longer_reply_containing_chat_is_not_small_talk(self):
        chat = RecordingChat(["CHAT vì đây là lời chào"])

        self.assertFalse(is_small_talk("hi", chat))

    def test_prompt_has_the_classification_rules_and_user_message_has_the_question(self):
        chat = RecordingChat(["CHAT"])

        is_small_talk("bạn là ai?", chat)

        system_message, user_message = chat.sent[0]
        self.assertEqual(system_message["role"], "system")
        self.assertEqual(system_message["content"], ROUTE_SYSTEM_PROMPT)
        self.assertIn("Chỉ trả về đúng một từ", ROUTE_SYSTEM_PROMPT)
        self.assertIn("Khi không chắc, chọn SEARCH.", ROUTE_SYSTEM_PROMPT)
        self.assertEqual(user_message, {"role": "user", "content": "Tin nhắn: bạn là ai?"})
        self.assertEqual(SMALL_TALK_LABEL, "CHAT")

    def test_ollama_down_raises_ollama_error(self):
        chat = FailingChat(ConnectionError("Failed to connect to Ollama."))

        with self.assertRaises(OllamaError) as caught:
            is_small_talk("hi", chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


class SmallTalkReplyTest(unittest.TestCase):
    def test_reply_uses_the_small_talk_prompt_and_the_question(self):
        chat = RecordingChat(["  Chào bạn!  "])

        reply = small_talk_reply("hi", chat)

        self.assertEqual(reply, "Chào bạn!")
        system_message, user_message = chat.sent[0]
        self.assertEqual(system_message["content"], SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("1-2 câu", SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("Không nêu nội dung cụ thể của tài liệu", SMALL_TALK_SYSTEM_PROMPT)
        self.assertEqual(user_message, {"role": "user", "content": "hi"})

    def test_ollama_down_raises_ollama_error(self):
        chat = FailingChat(ConnectionError("Failed to connect to Ollama."))

        with self.assertRaises(OllamaError) as caught:
            small_talk_reply("hi", chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


if __name__ == "__main__":
    unittest.main()
