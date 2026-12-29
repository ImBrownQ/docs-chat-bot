import unittest

from generation.history import HistoryTurn, clip_turn
from generation.routing import (
    ATTITUDE_SYSTEM_PROMPT,
    NEGATIVE_LABEL,
    NEGATIVE_REPLY,
    ROUTE_SYSTEM_PROMPT,
    ROUTING_HISTORY_CHARS,
    SMALL_TALK_LABEL,
    SMALL_TALK_SYSTEM_PROMPT,
    is_small_talk,
    small_talk_reply,
)
from ingestion.ollama import OllamaError
from tests.test_ask import FailingChat
from tests.test_generation_rewrite import RecordingChat


class IsSmallTalkTest(unittest.TestCase):
    def assert_small_talk(self, reply, expected):
        self.assertEqual(is_small_talk("hi", RecordingChat([reply])), expected, reply)

    def test_react_is_small_talk(self):
        self.assert_small_talk("REACT", True)

    def test_social_is_small_talk(self):
        self.assert_small_talk("SOCIAL", True)

    def test_react_and_social_is_small_talk(self):
        self.assert_small_talk("REACT, SOCIAL", True)

    def test_spacing_around_labels_is_tolerated(self):
        self.assert_small_talk("  REACT ,  SOCIAL \n", True)

    def test_react_and_ask_is_not_small_talk(self):
        self.assert_small_talk("REACT, ASK", False)

    def test_ask_is_not_small_talk(self):
        self.assert_small_talk("ASK", False)

    def test_social_and_ask_is_not_small_talk(self):
        self.assert_small_talk("SOCIAL, ASK", False)

    def test_empty_reply_is_not_small_talk(self):
        self.assert_small_talk("", False)
        self.assert_small_talk("   ", False)

    def test_unknown_label_is_not_small_talk(self):
        self.assert_small_talk("CHAT", False)
        self.assert_small_talk("REACT, UNKNOWN", False)

    def test_sentence_containing_a_label_is_not_small_talk(self):
        self.assert_small_talk("REACT vì đây là lời chào", False)

    def test_prompt_has_action_rules_and_no_history_message_has_only_the_message(self):
        chat = RecordingChat(["SOCIAL"])

        is_small_talk("bạn là ai?", chat)

        system_message, user_message = chat.sent[0]
        self.assertEqual(system_message["role"], "system")
        self.assertEqual(system_message["content"], ROUTE_SYSTEM_PROMPT)
        self.assertIn("REACT", ROUTE_SYSTEM_PROMPT)
        self.assertIn("SOCIAL", ROUTE_SYSTEM_PROMPT)
        self.assertIn("ASK", ROUTE_SYSTEM_PROMPT)
        self.assertIn("dấu phẩy", ROUTE_SYSTEM_PROMPT)
        self.assertIn("cụm danh từ", ROUTE_SYSTEM_PROMPT)
        self.assertEqual(user_message, {"role": "user", "content": "Tin nhắn mới nhất: bạn là ai?"})
        self.assertEqual(SMALL_TALK_LABEL, "CHAT")

    def test_classifier_sees_only_the_last_previous_turn_clipped(self):
        long_answer = "c" * (ROUTING_HISTORY_CHARS + 100)
        history = (
            HistoryTurn("Câu cũ", "Đáp cũ"),
            HistoryTurn("Câu gần", long_answer),
        )
        chat = RecordingChat(["ASK"])

        is_small_talk("sai bét", chat, history)

        user = chat.sent[0][1]["content"]
        clipped = clip_turn(HistoryTurn("Câu gần", long_answer), ROUTING_HISTORY_CHARS)
        self.assertIn("Lượt trước", user)
        self.assertIn("Câu gần", user)
        self.assertIn(clipped.answer, user)
        self.assertIn("…", user)
        self.assertNotIn("Câu cũ", user)
        self.assertNotIn("Đáp cũ", user)
        self.assertNotIn(long_answer, user)
        self.assertTrue(user.endswith("Tin nhắn mới nhất: sai bét"))

    def test_ollama_down_raises_ollama_error(self):
        chat = FailingChat(ConnectionError("Failed to connect to Ollama."))

        with self.assertRaises(OllamaError) as caught:
            is_small_talk("hi", chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


class SmallTalkReplyTest(unittest.TestCase):
    def test_attitude_then_small_talk_prompt_without_history(self):
        chat = RecordingChat(["NEUTRAL", "  Chào bạn!  "])

        reply = small_talk_reply("hi", chat)

        self.assertEqual(reply, "Chào bạn!")
        self.assertEqual(len(chat.sent), 2)
        attitude_system, attitude_user = chat.sent[0]
        reply_system, reply_user = chat.sent[1]
        self.assertEqual(attitude_system["content"], ATTITUDE_SYSTEM_PROMPT)
        self.assertEqual(reply_system["content"], SMALL_TALK_SYSTEM_PROMPT)
        self.assertEqual(attitude_user, {"role": "user", "content": "Tin nhắn mới nhất: hi"})
        self.assertEqual(reply_user, {"role": "user", "content": "Tin nhắn mới nhất: hi"})
        for label in ("NEGATIVE", "POSITIVE", "QUESTION", "NEUTRAL"):
            self.assertIn(label, ATTITUDE_SYSTEM_PROMPT)
        self.assertIn("Chỉ trả về đúng một từ", ATTITUDE_SYSTEM_PROMPT)
        self.assertIn("1-2 câu", SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("Không nêu nội dung cụ thể của tài liệu", SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("Không xin lỗi và không nhắc đến góp ý", SMALL_TALK_SYSTEM_PROMPT)
        self.assertNotIn("chỉ xin lỗi", SMALL_TALK_SYSTEM_PROMPT)
        self.assertNotIn("ghi nhận góp ý", SMALL_TALK_SYSTEM_PROMPT)

    def test_negative_returns_the_fixed_reply_with_no_normal_reply_call(self):
        history = (HistoryTurn("Câu trước?", "Đáp trước."),)
        chat = RecordingChat(["NEGATIVE"])

        reply = small_talk_reply("sai bét", chat, history)

        self.assertEqual(reply, NEGATIVE_REPLY)
        self.assertEqual(
            NEGATIVE_REPLY,
            "Xin lỗi vì câu trả lời chưa làm bạn hài lòng. Tôi sẽ ghi nhận góp ý này để tối ưu cho những lần sau.",
        )
        self.assertEqual(NEGATIVE_LABEL, "NEGATIVE")
        self.assertEqual(len(chat.sent), 1)
        system_message, user_message = chat.sent[0]
        self.assertEqual(system_message["content"], ATTITUDE_SYSTEM_PROMPT)
        self.assertIn("Câu trước?", user_message["content"])
        self.assertIn("Đáp trước.", user_message["content"])
        self.assertTrue(user_message["content"].endswith("Tin nhắn mới nhất: sai bét"))

    def test_other_or_odd_attitude_labels_reach_the_normal_reply(self):
        labels = ("POSITIVE", "QUESTION", "NEUTRAL", "", "negative", "NEGATIVE.", "NEGATIVE, POSITIVE", "UNKNOWN")
        for label in labels:
            with self.subTest(label=label):
                chat = RecordingChat([label, "  Câu trả lời bình thường.  "])

                reply = small_talk_reply("cảm ơn", chat)

                self.assertEqual(reply, "Câu trả lời bình thường.")
                self.assertEqual(len(chat.sent), 2)
                self.assertEqual(chat.sent[0][0]["content"], ATTITUDE_SYSTEM_PROMPT)
                self.assertEqual(chat.sent[1][0]["content"], SMALL_TALK_SYSTEM_PROMPT)

    def test_both_calls_see_only_the_last_previous_turn_clipped(self):
        long_answer = "d" * (ROUTING_HISTORY_CHARS + 100)
        history = (
            HistoryTurn("Câu cũ", "Đáp cũ"),
            HistoryTurn("Câu gần", long_answer),
        )
        chat = RecordingChat(["NEUTRAL", "Xin chào!"])

        reply = small_talk_reply("sai bét", chat, history)

        clipped = clip_turn(HistoryTurn("Câu gần", long_answer), ROUTING_HISTORY_CHARS)
        self.assertEqual(reply, "Xin chào!")
        self.assertEqual(len(chat.sent), 2)
        for _system_message, user_message in chat.sent:
            user = user_message["content"]
            self.assertIn("Lượt trước", user)
            self.assertIn("Câu gần", user)
            self.assertIn(clipped.answer, user)
            self.assertIn("…", user)
            self.assertNotIn("Câu cũ", user)
            self.assertNotIn("Đáp cũ", user)
            self.assertNotIn(long_answer, user)
            self.assertTrue(user.endswith("Tin nhắn mới nhất: sai bét"))

    def test_ollama_down_raises_ollama_error(self):
        chat = FailingChat(ConnectionError("Failed to connect to Ollama."))

        with self.assertRaises(OllamaError) as caught:
            small_talk_reply("hi", chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


if __name__ == "__main__":
    unittest.main()
