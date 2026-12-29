import unittest

from generation.prompt import (
    CURRENT_EVIDENCE_RULE,
    FAITHFUL_WORDING_RULE,
    NOT_FOUND,
    SYSTEM_PROMPT,
    build_messages,
    build_tool_result,
)
from tests.test_citations import labelled_chunk


def chunks():
    return [labelled_chunk(pages=(2,), text="đoạn một"), labelled_chunk(index=1, text="đoạn hai")]


class BuildMessagesTest(unittest.TestCase):
    def test_system_then_one_user_message_with_the_question_last(self):
        messages = build_messages("Hỏi gì?")

        self.assertEqual([message["role"] for message in messages], ["system", "user"])
        self.assertEqual(messages[0]["content"], SYSTEM_PROMPT)
        self.assertTrue(messages[1]["content"].endswith("Câu hỏi: Hỏi gì?"))
        self.assertEqual(messages[1]["content"], "Câu hỏi: Hỏi gì?")

    def test_history_block_comes_before_the_question(self):
        from generation.history import HistoryTurn
        history = (HistoryTurn("Câu trước?", "Đáp trước [1]."),)

        user = build_messages("Còn gì nữa?", history)[1]["content"]

        self.assertIn("Ngữ cảnh hội thoại", user)
        self.assertIn("Câu trước?", user)
        self.assertIn("Đáp trước [1].", user)
        self.assertLess(user.index("Ngữ cảnh hội thoại"), user.index("Câu hỏi: Còn gì nữa?"))
        self.assertTrue(user.endswith("Câu hỏi: Còn gì nữa?"))

    def test_build_messages_holds_no_document_chunks(self):
        user = build_messages("Hỏi gì?")[1]["content"]

        self.assertNotIn("[1] (a.pdf", user)

    def test_system_prompt_is_the_required_text(self):
        expected = (
            "Bạn là trợ lý hỏi đáp tài liệu nội bộ. Nếu tin nhắn chỉ là chào hỏi, cảm ơn hoặc hỏi về chính bạn, "
            "hãy trả lời ngắn gọn, không gọi công cụ. Mọi câu hỏi khác đều phải gọi search_documents trước khi "
            "trả lời, kể cả khi bạn nghĩ tài liệu không có. Chỉ dùng các đoạn tài liệu do search_documents trả về, "
            "không dùng kiến thức bên ngoài. Mỗi ý trong câu trả lời phải ghi nguồn bằng số của đoạn, dạng [1] hoặc "
            "[2]. Nếu các đoạn có thông tin liên quan đến câu hỏi, hãy trả lời bằng thông tin đó dù chưa chắc đủ. "
            f"Chỉ khi không đoạn nào liên quan đến câu hỏi, trả lời đúng một câu: {NOT_FOUND} "
            "Trả lời bằng tiếng Việt, ngắn gọn."
        )
        self.assertEqual(SYSTEM_PROMPT, expected)

    def test_system_prompt_contains_not_found_sentence(self):
        self.assertEqual(NOT_FOUND, "Không tìm thấy thông tin này trong tài liệu.")
        self.assertIn(NOT_FOUND, SYSTEM_PROMPT)

    def test_related_chunks_are_answered_even_when_partial(self):
        # 6 of 182 questions were "not found" although a found chunk held the answer (eval 21/12/2026)
        self.assertIn("có thông tin liên quan đến câu hỏi, hãy trả lời", SYSTEM_PROMPT)
        self.assertIn(f"Chỉ khi không đoạn nào liên quan đến câu hỏi, trả lời đúng một câu: {NOT_FOUND}", SYSTEM_PROMPT)
        self.assertIn("không gọi công cụ", SYSTEM_PROMPT)


class BuildToolResultTest(unittest.TestCase):
    def test_chunks_are_numbered_from_one_with_label(self):
        result = build_tool_result("Hỏi gì?", chunks())

        self.assertIn("[1] (a.pdf · trang 2 · A > B)\nđoạn một", result)
        self.assertIn("[2] (a.pdf · trang 3–4 · A > B)\nđoạn hai", result)

    def test_question_is_last(self):
        self.assertTrue(build_tool_result("Hỏi gì?", chunks()).endswith("Câu hỏi: Hỏi gì?"))

    def test_without_history_no_current_evidence_rule(self):
        result = build_tool_result("Hỏi gì?", chunks())

        self.assertNotIn(CURRENT_EVIDENCE_RULE, result)
        self.assertTrue(result.startswith("[1] (a.pdf"))

    def test_with_history_current_evidence_rule_comes_first(self):
        from generation.history import HistoryTurn
        history = (HistoryTurn("Câu trước?", "Đáp trước [1]."),)

        result = build_tool_result("Hỏi gì?", chunks(), history)

        self.assertTrue(result.startswith(CURRENT_EVIDENCE_RULE))
        self.assertIn("[1] (a.pdf · trang 2 · A > B)\nđoạn một", result)
        self.assertTrue(result.endswith("Câu hỏi: Hỏi gì?"))
        self.assertNotIn("Ngữ cảnh hội thoại", result)

    def test_faithful_wording_rule_is_the_required_text(self):
        self.assertEqual(
            FAITHFUL_WORDING_RULE,
            "Khi nêu thông tin từ các đoạn, giữ nguyên câu chữ, con số và đơn vị như trong đoạn; "
            "không diễn đạt lại, không quy đổi.",
        )

    def test_faithful_wording_rule_comes_after_chunks_and_before_the_question_without_history(self):
        result = build_tool_result("Hỏi gì?", chunks())
        blocks = result.split("\n\n")

        self.assertEqual(blocks[-2], FAITHFUL_WORDING_RULE)
        self.assertEqual(blocks[-1], "Câu hỏi: Hỏi gì?")
        self.assertLess(result.index("[2] (a.pdf · trang 3–4 · A > B)"), result.index(FAITHFUL_WORDING_RULE))
        self.assertEqual(result.count(FAITHFUL_WORDING_RULE), 1)

    def test_faithful_wording_rule_comes_after_chunks_and_before_the_question_with_history(self):
        from generation.history import HistoryTurn
        history = (HistoryTurn("Câu trước?", "Đáp trước [1]."),)

        result = build_tool_result("Hỏi gì?", chunks(), history)
        blocks = result.split("\n\n")

        self.assertEqual(blocks[-2], FAITHFUL_WORDING_RULE)
        self.assertEqual(blocks[-1], "Câu hỏi: Hỏi gì?")
        self.assertTrue(result.startswith(CURRENT_EVIDENCE_RULE))
        self.assertLess(result.index("[2] (a.pdf · trang 3–4 · A > B)"), result.index(FAITHFUL_WORDING_RULE))
        self.assertEqual(result.count(FAITHFUL_WORDING_RULE), 1)

    def test_empty_chunks_still_end_with_the_question(self):
        self.assertEqual(
            build_tool_result("Hỏi gì?", ()),
            f"{FAITHFUL_WORDING_RULE}\n\nCâu hỏi: Hỏi gì?",
        )


if __name__ == "__main__":
    unittest.main()
