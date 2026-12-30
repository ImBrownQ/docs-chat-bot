import unittest

from langchain_core.messages import AIMessage

from generation.history import HistoryTurn
from generation.rewrite import (
    CHALLENGE_REWRITE_RULE,
    HISTORY_HEADER,
    REWRITE_SYSTEM_PROMPT,
    TURN_SEPARATOR,
    RewriteError,
    keep_quoted_phrases,
    rewrite_question,
)
from retrieval.document_filter import quoted_phrases, quoted_source


class RecordingChat:
    model = "fake-chat"

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return AIMessage(content=reply)


HISTORY = (
    HistoryTurn("Hợp đồng thuê căn A-1205 có thời hạn bao lâu?", "Thời hạn là 24 tháng [1]."),
)


def old_rewrite_messages(question, history):
    turns = TURN_SEPARATOR.join(
        f"Câu hỏi: {turn.question}\nTrả lời: {turn.answer}" for turn in history)
    user_content = f"{HISTORY_HEADER}\n{turns}{TURN_SEPARATOR}Câu hỏi tiếp theo: {question}"
    return [
        {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


class RewriteQuestionTest(unittest.TestCase):
    def test_returns_the_rewritten_question_from_the_model(self):
        chat = RecordingChat(["  Điều khoản phạt trong hợp đồng thuê căn A-1205 là gì?  "])

        rewritten = rewrite_question("Còn điều khoản phạt thì sao?", HISTORY, chat)

        self.assertEqual(rewritten, "Điều khoản phạt trong hợp đồng thuê căn A-1205 là gì?")
        self.assertEqual(len(chat.sent), 1)

    def test_prompt_has_history_and_rewrite_rules(self):
        chat = RecordingChat(["Điều khoản phạt của hợp đồng A-1205?"])

        rewrite_question("Còn điều khoản phạt thì sao?", HISTORY, chat)

        messages = chat.sent[0]
        system = messages[0]["content"]
        user = messages[1]["content"]
        self.assertIn("độc lập", system)
        self.assertIn("Không trả lời câu hỏi", system)
        self.assertIn("không bịa", system.casefold())
        self.assertIn("Hợp đồng thuê căn A-1205", user)
        self.assertIn("Thời hạn là 24 tháng [1].", user)
        self.assertIn("Còn điều khoản phạt thì sao?", user)

    def test_without_history_the_question_is_returned_without_calling_the_model(self):
        chat = RecordingChat([])

        rewritten = rewrite_question("Hỏi gì?", (), chat)

        self.assertEqual(rewritten, "Hỏi gì?")
        self.assertEqual(chat.sent, [])

    def test_challenge_appends_the_rule_to_the_system_prompt(self):
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("ủa sao lúc nãy bảo không có?", HISTORY, chat, is_challenge=True)

        self.assertEqual(chat.sent[0][0]["content"], f"{REWRITE_SYSTEM_PROMPT} {CHALLENGE_REWRITE_RULE}")
        self.assertIn("bỏ phần thái độ", CHALLENGE_REWRITE_RULE)
        self.assertIn("các số nguồn dạng [n]", CHALLENGE_REWRITE_RULE)

    def test_default_messages_equal_the_old_messages(self):
        question = "Hỏi tiếp?"
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question(question, HISTORY, chat)

        self.assertEqual(chat.sent[0], old_rewrite_messages(question, HISTORY))

    def test_explicit_false_equals_the_old_messages(self):
        question = "Hỏi tiếp?"
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question(question, HISTORY, chat, is_challenge=False)

        self.assertEqual(chat.sent[0], old_rewrite_messages(question, HISTORY))

    def test_challenge_keeps_quoted_phrases(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        chat = RecordingChat(["Điều khoản phạt của hợp đồng thuê A-1205 là gì?"])

        rewritten = rewrite_question(question, HISTORY, chat, is_challenge=True)

        self.assertEqual(
            quoted_source(rewritten, {"data/a.pdf": "Hợp đồng thuê A-1205"}), "data/a.pdf")
        self.assertEqual(chat.sent[0][0]["content"], f"{REWRITE_SYSTEM_PROMPT} {CHALLENGE_REWRITE_RULE}")

    def test_empty_model_reply_raises_rewrite_error(self):
        chat = RecordingChat(["   "])

        with self.assertRaises(RewriteError):
            rewrite_question("Hỏi tiếp?", HISTORY, chat)

    def test_connection_error_becomes_rewrite_error_with_hint(self):
        chat = RecordingChat([ConnectionError("refused")])

        with self.assertRaises(RewriteError) as caught:
            rewrite_question("Hỏi tiếp?", HISTORY, chat)

        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_other_model_error_becomes_rewrite_error(self):
        chat = RecordingChat([RuntimeError("boom")])

        with self.assertRaises(RewriteError):
            rewrite_question("Hỏi tiếp?", HISTORY, chat)

    def test_prompt_asks_to_keep_quoted_phrases_verbatim(self):
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("Hỏi tiếp?", HISTORY, chat)

        self.assertIn("ngoặc kép", chat.sent[0][0]["content"])

    def test_model_dropping_quotes_gets_the_document_name_quoted_back(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        rewritten = rewrite_question(
            question, HISTORY, RecordingChat(["Điều khoản phạt của hợp đồng thuê A-1205 là gì?"]))

        self.assertEqual(
            quoted_source(rewritten, {"data/a.pdf": "Hợp đồng thuê A-1205"}), "data/a.pdf")
        self.assertEqual(len(quoted_phrases(rewritten)), 1)

    def test_model_keeping_the_quoted_phrase_is_not_changed(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        reply = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'

        rewritten = rewrite_question(question, HISTORY, RecordingChat([reply]))

        self.assertEqual(rewritten, reply)
        self.assertEqual(keep_quoted_phrases(question, reply), reply)

    def test_changing_quote_style_still_counts_as_kept(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        reply = "Điều khoản phạt trong “Hợp đồng thuê A-1205” là gì?"

        rewritten = rewrite_question(question, HISTORY, RecordingChat([reply]))

        self.assertEqual(rewritten, reply)

    def test_without_quoted_phrases_the_rewrite_is_unchanged(self):
        reply = "Điều khoản phạt trong hợp đồng là gì?"

        self.assertEqual(rewrite_question("Còn phạt thì sao?", HISTORY, RecordingChat([reply])), reply)

    def test_prompt_only_uses_the_bounded_recent_history(self):
        turns = tuple(
            HistoryTurn(f"Câu hỏi cũ {number}", f"Trả lời cũ {number} " + "x" * 50) for number in range(7))
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("Hỏi tiếp?", turns, chat)

        user = chat.sent[0][1]["content"]
        self.assertIn("Câu hỏi cũ 6", user)
        self.assertNotIn("Câu hỏi cũ 1", user)
        self.assertNotIn("Câu hỏi cũ 0", user)


if __name__ == "__main__":
    unittest.main()
