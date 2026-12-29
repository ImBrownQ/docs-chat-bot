import unittest

from generation.history import HistoryTurn, clip_turn
from generation.routing import (
    ATTITUDE_SYSTEM_PROMPT,
    NEGATIVE_LABEL,
    NEGATIVE_REPLY,
    ROUTE_SYSTEM_PROMPT,
    ROUTING_HISTORY_CHARS,
    SMALL_TALK_FALLBACK,
    SMALL_TALK_LABEL,
    SMALL_TALK_SYSTEM_PROMPT,
    UNCLEAR_REACTION_REPLY,
    is_small_talk_actions,
    is_unclear_reaction,
    normalize_label,
    route_actions,
    route_messages,
    small_talk_reply,
)
from ingestion.ollama import OllamaError
from tests.test_ask import FailingChat
from tests.test_generation_rewrite import RecordingChat


class IsSmallTalkTest(unittest.TestCase):
    def assert_small_talk(self, reply, expected):
        actions = route_actions("hi", RecordingChat([reply]))
        self.assertEqual(is_small_talk_actions(actions), expected, reply)

    def test_route_actions_returns_the_action_set(self):
        self.assertEqual(route_actions("hi", RecordingChat(["REACT, SOCIAL"])),
                         frozenset({"REACT", "SOCIAL"}))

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

        route_actions("bạn là ai?", chat)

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

    def test_prompts_do_not_name_the_chatbot_tro_ly(self):
        for prompt in (ROUTE_SYSTEM_PROMPT, ATTITUDE_SYSTEM_PROMPT, SMALL_TALK_SYSTEM_PROMPT):
            with self.subTest(prompt=prompt[:40]):
                self.assertIn("chatbot", prompt)
                self.assertNotIn("trợ lý", prompt)
        previous = HistoryTurn("Câu cũ?", "Đáp cũ.")
        user = route_messages("câu tiếp", previous)[1]["content"]
        self.assertIn("Chatbot: Đáp cũ.", user)
        self.assertNotIn("Trợ lý:", user)

    def test_classifier_sees_only_the_last_previous_turn_clipped(self):
        long_answer = "c" * (ROUTING_HISTORY_CHARS + 100)
        history = (
            HistoryTurn("Câu cũ", "Đáp cũ"),
            HistoryTurn("Câu gần", long_answer),
        )
        chat = RecordingChat(["ASK"])

        route_actions("sai bét", chat, history)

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
            route_actions("hi", chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


class SmallTalkReplyTest(unittest.TestCase):
    def test_attitude_then_small_talk_prompt_without_history(self):
        chat = RecordingChat(["NEUTRAL", "  Chào bạn!  "])

        reply = small_talk_reply("hi", chat, (), {"SOCIAL"})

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
        self.assertIn("mỉa mai", ATTITUDE_SYSTEM_PROMPT)
        self.assertIn("tiếng lóng", ATTITUDE_SYSTEM_PROMPT)
        self.assertIn("nhận xét hay chửi chatbot không phải là câu hỏi", ATTITUDE_SYSTEM_PROMPT)
        self.assertIn("1-2 câu", SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("Không nêu nội dung cụ thể của tài liệu", SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("Không xin lỗi và không nhắc đến góp ý", SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("tin nhắn đầu tiên", SMALL_TALK_SYSTEM_PROMPT)
        self.assertIn("không nhắc đến cuộc trao đổi", SMALL_TALK_SYSTEM_PROMPT)
        self.assertNotIn("chỉ xin lỗi", SMALL_TALK_SYSTEM_PROMPT)
        self.assertNotIn("ghi nhận góp ý", SMALL_TALK_SYSTEM_PROMPT)

    def test_negative_returns_the_fixed_reply_with_no_normal_reply_call(self):
        history = (HistoryTurn("Câu trước?", "Đáp trước."),)
        chat = RecordingChat(["NEGATIVE"])

        reply = small_talk_reply("sai bét", chat, history, {"REACT"})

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

    def test_normalize_label_ignores_surrounding_markup_case_and_whitespace(self):
        negative_forms = (
            "NEGATIVE", " negative ", "NEGATIVE.", "**NEGATIVE**", "(NEGATIVE)", "`NEGATIVE`!", "Negative",
        )
        for label in negative_forms:
            with self.subTest(label=label):
                self.assertEqual(normalize_label(label), NEGATIVE_LABEL)
        other_labels = ("", "POSITIVE", "NOT NEGATIVE", "NEGATIVE, POSITIVE", "NEGATIVE vì sai")
        for label in other_labels:
            with self.subTest(label=label):
                self.assertNotEqual(normalize_label(label), NEGATIVE_LABEL)

    def test_normalised_negative_forms_return_the_fixed_reply_with_one_call(self):
        for label in ("NEGATIVE", "Negative", "NEGATIVE.", "**NEGATIVE**", "  NEGATIVE!  "):
            with self.subTest(label=label):
                chat = RecordingChat([label])

                reply = small_talk_reply("sai bét", chat, (), {"REACT"})

                self.assertEqual(reply, NEGATIVE_REPLY)
                self.assertEqual(len(chat.sent), 1)

    def test_other_or_odd_attitude_labels_reach_the_normal_reply(self):
        labels = ("POSITIVE", "QUESTION", "NEUTRAL", "", "NEGATIVE, POSITIVE", "NOT NEGATIVE", "UNKNOWN")
        for label in labels:
            with self.subTest(label=label):
                chat = RecordingChat([label, "  Câu trả lời bình thường.  "])

                reply = small_talk_reply("cảm ơn", chat, (), {"SOCIAL"})

                self.assertEqual(reply, "Câu trả lời bình thường.")
                self.assertEqual(len(chat.sent), 2)
                self.assertEqual(chat.sent[0][0]["content"], ATTITUDE_SYSTEM_PROMPT)
                self.assertEqual(chat.sent[1][0]["content"], SMALL_TALK_SYSTEM_PROMPT)

    def test_unclear_reaction_table(self):
        cases = (
            ({"REACT"}, "POSITIVE", False),
            ({"REACT"}, "NEGATIVE", False),
            ({"REACT"}, "NEUTRAL", True),
            ({"REACT"}, "QUESTION", True),
            ({"REACT"}, "", True),
            ({"REACT"}, "UNKNOWN", True),
            ({"REACT", "SOCIAL"}, "POSITIVE", False),
            ({"REACT", "SOCIAL"}, "NEGATIVE", False),
            ({"REACT", "SOCIAL"}, "NEUTRAL", True),
            ({"REACT", "SOCIAL"}, "QUESTION", False),
            ({"REACT", "SOCIAL"}, "", True),
            ({"REACT", "SOCIAL"}, "UNKNOWN", True),
            ({"SOCIAL"}, "POSITIVE", False),
            ({"SOCIAL"}, "NEGATIVE", False),
            ({"SOCIAL"}, "NEUTRAL", False),
            ({"SOCIAL"}, "QUESTION", False),
            ({"SOCIAL"}, "", False),
            ({"SOCIAL"}, "UNKNOWN", False),
        )
        for actions, attitude, expected in cases:
            with self.subTest(actions=actions, attitude=attitude):
                self.assertEqual(is_unclear_reaction(actions, attitude), expected)

    def test_unclear_pure_reaction_returns_fixed_reply_without_reply_call(self):
        for attitude in ("NEUTRAL", "QUESTION", "", "UNKNOWN", "**MAYBE**"):
            with self.subTest(attitude=attitude):
                chat = RecordingChat([attitude])

                reply = small_talk_reply("bot như cc", chat, (), {"REACT"})

                self.assertEqual(reply, UNCLEAR_REACTION_REPLY)
                self.assertEqual(
                    UNCLEAR_REACTION_REPLY,
                    "Cảm ơn bạn đã phản hồi, xin lỗi nếu câu trả lời chưa như bạn mong muốn. "
                    "Tôi sẽ ghi nhận để tối ưu cho những lần sau.",
                )
                self.assertNotIn("?", reply)
                self.assertEqual(len(chat.sent), 1)

    def test_pure_reaction_positive_or_negative_keeps_existing_behaviour(self):
        positive_chat = RecordingChat(["POSITIVE", "Hay quá!"])

        positive_reply = small_talk_reply("hay phết", positive_chat, (), {"REACT"})

        self.assertEqual(positive_reply, "Hay quá!")
        self.assertEqual(len(positive_chat.sent), 2)
        negative_chat = RecordingChat(["NEGATIVE"])

        negative_reply = small_talk_reply("sai bét", negative_chat, (), {"REACT"})

        self.assertEqual(negative_reply, NEGATIVE_REPLY)
        self.assertEqual(len(negative_chat.sent), 1)

    def test_social_and_reaction_social_follows_the_widened_rule(self):
        social_chat = RecordingChat(["NEUTRAL", "Chào bạn!"])

        social_reply = small_talk_reply("hi", social_chat, (), {"SOCIAL"})

        self.assertEqual(social_reply, "Chào bạn!")
        self.assertEqual(len(social_chat.sent), 2)
        self.assertEqual(social_chat.sent[1][0]["content"], SMALL_TALK_SYSTEM_PROMPT)
        unclear_chat = RecordingChat(["NEUTRAL"])

        unclear_reply = small_talk_reply("bot như cc", unclear_chat, (), {"REACT", "SOCIAL"})

        self.assertEqual(unclear_reply, UNCLEAR_REACTION_REPLY)
        self.assertEqual(len(unclear_chat.sent), 1)
        question_chat = RecordingChat(["QUESTION", "Tôi làm được nhiều thứ."])

        question_reply = small_talk_reply("ghê, bạn làm được gì vậy?", question_chat, (), {"REACT", "SOCIAL"})

        self.assertEqual(question_reply, "Tôi làm được nhiều thứ.")
        self.assertEqual(len(question_chat.sent), 2)
        self.assertEqual(question_chat.sent[1][0]["content"], SMALL_TALK_SYSTEM_PROMPT)

    def test_empty_small_talk_reply_returns_fixed_sentence_without_a_question(self):
        for attitude, reply_text in (("NEUTRAL", ""), ("", "   "), ("POSITIVE", "\n")):
            with self.subTest(attitude=attitude, reply_text=reply_text):
                chat = RecordingChat([attitude, reply_text])

                reply = small_talk_reply("hi", chat, (), {"SOCIAL"})

                self.assertEqual(reply, SMALL_TALK_FALLBACK)
                self.assertIn("tài liệu", reply)
                self.assertNotIn("?", reply)
                self.assertEqual(len(chat.sent), 2)

    def test_both_calls_see_only_the_last_previous_turn_clipped(self):
        long_answer = "d" * (ROUTING_HISTORY_CHARS + 100)
        history = (
            HistoryTurn("Câu cũ", "Đáp cũ"),
            HistoryTurn("Câu gần", long_answer),
        )
        chat = RecordingChat(["NEUTRAL", "Xin chào!"])

        reply = small_talk_reply("cảm ơn", chat, history, {"SOCIAL"})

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
            self.assertTrue(user.endswith("Tin nhắn mới nhất: cảm ơn"))

    def test_ollama_down_raises_ollama_error(self):
        chat = FailingChat(ConnectionError("Failed to connect to Ollama."))

        with self.assertRaises(OllamaError) as caught:
            small_talk_reply("hi", chat, (), {"SOCIAL"})

        self.assertEqual(caught.exception.hint, "ollama serve")


if __name__ == "__main__":
    unittest.main()
