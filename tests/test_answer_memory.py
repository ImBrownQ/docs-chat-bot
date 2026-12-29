import unittest

from langchain_core.messages import ToolMessage

from generation.answer import answer_question
from generation.history import HistoryTurn
from generation.prompt import CURRENT_EVIDENCE_RULE, SYSTEM_PROMPT, build_messages, build_tool_result
from ingestion.ollama import OllamaError
from tests.chat_fakes import BoundError, DirectReply, FixedChat, RecordingChat, Search
from tests.store_fakes import stored_table
from tests.test_retriever import retriever_for


class RecordingRetriever:
    def __init__(self, documents):
        self.documents = documents
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return self.documents


HISTORY = (
    HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?", "Hợp đồng có thời hạn 24 tháng [1]."),
)


class PromptHistoryTest(unittest.TestCase):
    def setUp(self):
        from tests.test_citations import labelled_chunk
        self.chunks = [labelled_chunk(pages=(2,), text="đoạn hiện tại một"),
                       labelled_chunk(index=1, text="đoạn hiện tại hai")]

    def test_no_history_keeps_the_prompt_shape_and_chunks_live_in_the_tool_result(self):
        messages = build_messages("Hỏi gì?")
        tool_result = build_tool_result("Hỏi gì?", self.chunks)

        self.assertEqual(messages[0]["content"], SYSTEM_PROMPT)
        self.assertEqual(messages[1]["content"], "Câu hỏi: Hỏi gì?")
        self.assertNotIn("Ngữ cảnh hội thoại", messages[1]["content"])
        self.assertIn("[1] (a.pdf · trang 2 · A > B)\nđoạn hiện tại một", tool_result)
        self.assertIn("[2] (a.pdf · trang 3–4 · A > B)\nđoạn hiện tại hai", tool_result)
        self.assertTrue(tool_result.endswith("Câu hỏi: Hỏi gì?"))

    def test_history_is_marked_as_context_and_current_chunks_are_the_only_evidence(self):
        messages = build_messages("Còn phạt thì sao?", HISTORY)
        tool_result = build_tool_result("Còn phạt thì sao?", self.chunks, HISTORY)

        self.assertEqual(messages[0]["content"], SYSTEM_PROMPT)
        user = messages[1]["content"]
        self.assertIn("Ngữ cảnh hội thoại", user)
        self.assertIn("Hợp đồng có thời hạn 24 tháng [1].", user)
        self.assertTrue(tool_result.startswith(CURRENT_EVIDENCE_RULE))
        self.assertIn("không dùng lại", tool_result.casefold())
        self.assertNotIn("Ngữ cảnh hội thoại", tool_result)
        self.assertIn("[1] (a.pdf · trang 2 · A > B)\nđoạn hiện tại một", tool_result)
        self.assertIn("[2] (a.pdf · trang 3–4 · A > B)\nđoạn hiện tại hai", tool_result)
        self.assertTrue(tool_result.endswith("Câu hỏi: Còn phạt thì sao?"))


class AnswerWithMemoryTest(unittest.TestCase):
    def setUp(self):
        self.table = stored_table()
        self.documents = retriever_for(self.table).invoke("nhân viên làm tại nhà")

    def test_without_history_uses_the_original_question_and_no_history_prompt(self):
        chat = FixedChat("Trả lời [1].")
        retriever = RecordingRetriever(self.documents)

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(answer.rewritten_question, "")
        self.assertIn("Câu hỏi: Hỏi gì?", chat.bound_sent[0][1]["content"])
        self.assertNotIn("Ngữ cảnh hội thoại", chat.bound_sent[0][1]["content"])
        self.assertNotIn(CURRENT_EVIDENCE_RULE, str(chat.plain_sent[0]))

    def test_with_history_uses_the_scripted_follow_up_query_for_search(self):
        rewritten = "Điều khoản phạt trong hợp đồng A-1205 là gì?"
        chat = RecordingChat([Search(rewritten), "Mức phạt là 5 triệu [2]."])
        retriever = RecordingRetriever(self.documents)

        answer = answer_question("Còn điều khoản phạt thì sao?", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, [rewritten])
        self.assertEqual(answer.rewritten_question, rewritten)
        self.assertIn("Ngữ cảnh hội thoại", chat.bound_sent[0][1]["content"])
        self.assertIn("Hợp đồng có thời hạn 24 tháng [1].", chat.bound_sent[0][1]["content"])
        [tool_message] = [message for message in chat.plain_sent[0] if isinstance(message, ToolMessage)]
        self.assertTrue(tool_message.content.startswith(CURRENT_EVIDENCE_RULE))

    def test_new_citations_only_point_to_current_chunks_not_history_citations(self):
        history = (HistoryTurn("Câu cũ", "Câu trả lời cũ [2]."),)
        chat = RecordingChat([Search("Câu hỏi độc lập?"), "Theo đoạn [2] mức phạt là 5 triệu."])

        answer = answer_question(
            "Còn phạt thì sao?", RecordingRetriever(self.documents), chat, history=history)

        number, chunk = answer.citations[0]
        self.assertEqual(number, 2)
        self.assertEqual(chunk, answer.chunks[1])
        [tool_message] = [message for message in chat.plain_sent[0] if isinstance(message, ToolMessage)]
        self.assertIn("[2] (a.pdf · trang 1 · Chương 1)", tool_message.content)
        self.assertNotIn("Câu trả lời cũ [2].", tool_message.content)

    def test_direct_reply_with_history_skips_search(self):
        chat = RecordingChat([DirectReply("Chào bạn!")])
        retriever = RecordingRetriever(self.documents)

        answer = answer_question("Còn phạt thì sao?", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, [])
        self.assertEqual(answer.text, "Chào bạn!")
        self.assertEqual(answer.chunks, ())
        self.assertEqual(answer.rewritten_question, "")

    def test_first_model_error_on_follow_up_does_not_search(self):
        chat = RecordingChat([BoundError(ConnectionError("refused"))])
        retriever = RecordingRetriever(self.documents)

        with self.assertRaises(OllamaError):
            answer_question("Còn phạt thì sao?", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 1)

    def test_second_model_error_on_follow_up_still_searched(self):
        rewritten = "Điều khoản phạt trong hợp đồng A-1205 là gì?"
        chat = RecordingChat([Search(rewritten), ConnectionError("refused")])
        retriever = RecordingRetriever(self.documents)

        with self.assertRaises(OllamaError):
            answer_question("Còn phạt thì sao?", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, [rewritten])

    def test_history_without_answers_behaves_like_no_history(self):
        from generation.history import turns_from_exchanges
        self.assertEqual(turns_from_exchanges([type("E", (), {"question": "Lỗi", "answer": None})()]), ())
        chat = FixedChat("Trả lời [1].")
        retriever = RecordingRetriever(self.documents)

        answer = answer_question("Hỏi gì?", retriever, chat, history=())

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertNotIn("Ngữ cảnh hội thoại", chat.bound_sent[0][1]["content"])
        self.assertEqual(answer.rewritten_question, "")

    def test_prompt_uses_only_the_bounded_recent_history(self):
        turns = tuple(
            HistoryTurn(f"Câu hỏi cũ {number}", f"Trả lời cũ {number} " + "x" * 50) for number in range(7))
        chat = FixedChat("Trả lời [1].")

        answer_question("Hỏi tiếp?", RecordingRetriever(self.documents), chat, history=turns)

        user = chat.bound_sent[0][1]["content"]
        self.assertIn("Câu hỏi cũ 6", user)
        self.assertNotIn("Câu hỏi cũ 1", user)
        self.assertNotIn("Câu hỏi cũ 0", user)


if __name__ == "__main__":
    unittest.main()
