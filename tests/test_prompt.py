import unittest

from langchain_core.messages.utils import convert_to_messages

from generation.prompt import ANSWER_RULE, NOT_FOUND, SYSTEM_PROMPT, build_messages
from tests.test_citations import labelled_chunk


class BuildMessagesTest(unittest.TestCase):
    def setUp(self):
        chunks = [labelled_chunk(pages=(2,), text="đoạn một"), labelled_chunk(index=1, text="đoạn hai")]
        self.messages = build_messages("Hỏi gì?", chunks)

    def test_chunks_come_as_the_result_of_a_search(self):
        roles = [message["role"] for message in self.messages]
        self.assertEqual(roles, ["system", "user", "assistant", "tool"])
        self.assertEqual(self.messages[1]["content"], "Câu hỏi: Hỏi gì?")
        self.assertEqual(self.messages[0]["content"], SYSTEM_PROMPT)

    def test_langchain_reads_the_search_call_and_its_result_as_a_pair(self):
        _, _, call, result = convert_to_messages(self.messages)

        self.assertEqual(call.tool_calls[0]["name"], "search_documents")
        self.assertEqual(call.tool_calls[0]["args"], {"query": "Hỏi gì?"})
        self.assertEqual(result.tool_call_id, call.tool_calls[0]["id"])

    def test_chunks_numbered_from_one_with_label(self):
        user = self.messages[3]["content"]

        self.assertIn("[1] (a.pdf · trang 2 · A > B)\nđoạn một", user)
        self.assertIn("[2] (a.pdf · trang 3–4 · A > B)\nđoạn hai", user)

    def test_question_is_last(self):
        self.assertTrue(self.messages[3]["content"].endswith(f"đoạn hai\n\n{ANSWER_RULE}\n\nCâu hỏi: Hỏi gì?"))

    def test_tables_are_compacted(self):
        chunk = labelled_chunk(text="| Mã |  Giá |\n|--------|--------|\n| A | 1 |")

        self.assertIn("\n|---|---|\n| A | 1 |", build_messages("Hỏi gì?", [chunk])[3]["content"])

    def test_system_prompt_contains_not_found_sentence(self):
        self.assertEqual(NOT_FOUND, "Không tìm thấy thông tin này trong tài liệu.")
        self.assertIn(NOT_FOUND, SYSTEM_PROMPT)

    def test_related_chunks_are_answered_even_when_partial(self):
        # 6 of 182 questions were "not found" although a found chunk held the answer (eval 21/12/2026)
        self.assertIn("có thông tin liên quan đến câu hỏi, hãy trả lời", SYSTEM_PROMPT)
        self.assertIn(f"Chỉ khi không đoạn nào liên quan đến câu hỏi, trả lời đúng một câu: {NOT_FOUND}", SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
