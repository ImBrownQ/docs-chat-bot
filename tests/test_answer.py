import unittest

from langchain_core.messages import AIMessage, ToolMessage

from generation.answer import answer_question, says_not_found
from generation.document_search import SEARCH_TOOL, SEARCH_TOOL_NAME
from generation.prompt import NOT_FOUND
from ingestion.errors import ServiceError
from ingestion.ollama import OllamaError
from retrieval.retriever import EmptyIndexError
from tests.chat_fakes import BoundError, DirectReply, FixedChat, RecordingChat, Search, ToolCalls
from tests.store_fakes import memory_table, stored_table
from tests.test_retriever import retriever_for


class QueriesRetriever:
    """Returns fixed documents and records every query it was asked."""

    def __init__(self, documents):
        self.documents = list(documents)
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return list(self.documents)


def refuse_connection(messages):
    """What the ollama library raises when the server is down."""
    raise ConnectionError("Failed to connect to Ollama.")


def tool_messages(messages):
    return [message for message in messages if isinstance(message, ToolMessage)]


def ask(text):
    return answer_question("Hỏi gì?", retriever_for(stored_table()), FixedChat(text))


class AnswerQuestionTest(unittest.TestCase):
    def test_answer_with_citation(self):
        answer = ask("Nhân viên làm tại nhà hai ngày [1].")

        self.assertTrue(answer.cited)
        self.assertFalse(answer.not_found)
        self.assertEqual(len(answer.citations), 1)
        number, chunk = answer.citations[0]
        self.assertEqual(number, 1)
        self.assertEqual(chunk.chunk_id, "data/a.pdf#0")

    def test_answer_without_citation_is_flagged(self):
        answer = ask("Nhân viên làm tại nhà hai ngày.")

        self.assertIs(answer.cited, False)
        self.assertEqual(answer.citations, ())

    def test_out_of_range_number_is_not_a_citation(self):
        self.assertIs(ask("Câu trả lời [9].").cited, False)

    def test_not_found_answer_counts_as_cited(self):
        answer = ask(NOT_FOUND)

        self.assertTrue(answer.not_found)
        self.assertTrue(answer.cited)
        self.assertEqual(answer.citations, ())

    def test_not_found_drops_what_the_model_added(self):
        answer = ask(f"{NOT_FOUND}\n\n*Lưu ý: đoạn [1] có biểu đồ.*")

        self.assertTrue(answer.not_found)
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.citations, ())

    def test_lowercase_not_found_after_a_lead_in_is_not_found(self):
        # verbatim answer to gs_docx_07_ta_trinh_mua_sam-note, eval report of 17/12/2026
        text = ("Dựa trên tài liệu được cung cấp, không tìm thấy thông tin này trong tài liệu.\n\n"
                "*Lưu ý: Tài liệu [1] chỉ nêu lý do mua (6 xe mới vì 2 xe cũ hỏng), tài liệu [4] mô tả quy trình "
                "phê duyệt chung cho việc đăng ký nhân sự linh hoạt chứ không phải quy trình cụ thể cho tờ trình "
                "mua sắm xe đẩy, và tài liệu [5] là hợp đồng dịch vụ vệ sinh kho.*")

        answer = ask(text)

        self.assertTrue(answer.not_found)
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.citations, ())

    def test_chat_receives_the_found_chunks(self):
        chat = FixedChat("ok [1]")

        answer_question("Hỏi gì?", retriever_for(stored_table()), chat)

        [tool_message] = tool_messages(chat.plain_sent[0])
        self.assertIn("[1] (a.pdf · trang 1 · Chương 1)", tool_message.content)

    def test_answer_keeps_every_found_chunk(self):
        answer = ask("Nhân viên làm tại nhà hai ngày [1].")

        self.assertEqual(len(answer.chunks), 5)
        self.assertEqual(answer.chunks[0].chunk_id, "data/a.pdf#0")

    def test_not_found_keeps_found_chunks(self):
        self.assertEqual(len(ask(NOT_FOUND).chunks), 5)

    def test_direct_reply_skips_search(self):
        documents = retriever_for(stored_table()).invoke("x")
        retriever = QueriesRetriever(documents)
        chat = RecordingChat([DirectReply("  Chào bạn!  ")])

        answer = answer_question("Chào bạn", retriever, chat)

        self.assertEqual(answer.text, "Chào bạn!")
        self.assertEqual(answer.citations, ())
        self.assertIs(answer.cited, False)
        self.assertIs(answer.not_found, False)
        self.assertEqual(answer.chunks, ())
        self.assertEqual(answer.rewritten_question, "")
        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 1)
        self.assertEqual(chat.plain_sent, [])
        self.assertEqual(chat.bound_tools, [[SEARCH_TOOL]])

    def test_tool_call_then_answer_uses_the_search_result(self):
        retriever = retriever_for(stored_table())
        chat = RecordingChat(["Hai ngày mỗi tuần [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(answer.text, "Hai ngày mỗi tuần [1].")
        self.assertTrue(answer.cited)
        self.assertEqual(answer.chunks[0].chunk_id, "data/a.pdf#0")
        self.assertEqual(len(answer.chunks), 5)
        self.assertEqual(len(chat.bound_sent), 1)
        self.assertEqual(len(chat.plain_sent), 1)
        serialized = str(chat.plain_sent[0])
        self.assertIn("[1] (a.pdf · trang 1 · Chương 1)", serialized)
        self.assertIn("Câu hỏi: Hỏi gì?", serialized)

    def test_first_model_call_error_raises_ollama_error_before_search(self):
        retriever = QueriesRetriever([])
        chat = RecordingChat([BoundError(ConnectionError("refused"))])

        with self.assertRaises(OllamaError) as caught:
            answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(caught.exception.hint, "ollama serve")
        self.assertEqual(retriever.queries, [])

    def test_second_model_call_error_raises_ollama_error_after_search(self):
        retriever = QueriesRetriever([])
        chat = RecordingChat([ConnectionError("refused")])

        with self.assertRaises(OllamaError) as caught:
            answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(caught.exception.hint, "ollama serve")
        self.assertEqual(retriever.queries, ["Hỏi gì?"])

    def test_retriever_error_is_not_wrapped_into_chat_ollama_error(self):
        class BrokenRetriever:
            def invoke(self, query):
                raise ConnectionError("search backend down")

        chat = RecordingChat(["ok [1]."])

        with self.assertRaises(ConnectionError):
            answer_question("Hỏi gì?", BrokenRetriever(), chat)

    def test_retriever_service_error_propagates_unchanged(self):
        class BrokenRetriever:
            def invoke(self, query):
                raise ServiceError("embedder failed", hint="fix embedder")

        chat = RecordingChat(["ok [1]."])

        with self.assertRaises(ServiceError) as caught:
            answer_question("Hỏi gì?", BrokenRetriever(), chat)

        self.assertEqual(str(caught.exception), "embedder failed")
        self.assertEqual(caught.exception.hint, "fix embedder")

    def test_not_found_without_search_forces_one_search_and_answers(self):
        documents = retriever_for(stored_table()).invoke("x")
        retriever = QueriesRetriever(documents)
        chat = RecordingChat([DirectReply(NOT_FOUND), "Hai ngày mỗi tuần [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(answer.text, "Hai ngày mỗi tuần [1].")
        self.assertFalse(answer.not_found)
        self.assertEqual(answer.rewritten_question, "")
        messages = chat.plain_sent[0]
        assistant = messages[2]
        self.assertIsInstance(assistant, AIMessage)
        self.assertEqual(len(assistant.tool_calls), 1)
        self.assertEqual(assistant.tool_calls[0]["name"], SEARCH_TOOL_NAME)
        self.assertEqual(assistant.tool_calls[0]["args"], {"query": "Hỏi gì?"})
        [tool_message] = tool_messages(messages)
        self.assertEqual(tool_message.tool_call_id, assistant.tool_calls[0]["id"])
        self.assertIn("[1] (a.pdf · trang 1 · Chương 1)", tool_message.content)

    def test_not_found_sentence_after_apology_without_search_forces_search(self):
        documents = retriever_for(stored_table()).invoke("x")
        retriever = QueriesRetriever(documents)
        chat = RecordingChat([
            DirectReply("Xin lỗi. Không tìm thấy thông tin này trong tài liệu."),
            "Hai ngày mỗi tuần [1].",
        ])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(answer.text, "Hai ngày mỗi tuần [1].")
        assistant = chat.plain_sent[0][2]
        self.assertIsInstance(assistant, AIMessage)
        self.assertEqual(assistant.tool_calls[0]["args"], {"query": "Hỏi gì?"})

    def test_not_found_sentence_with_citation_lead_in_without_search_forces_search(self):
        documents = retriever_for(stored_table()).invoke("x")
        retriever = QueriesRetriever(documents)
        chat = RecordingChat([
            DirectReply("[1] KHÔNG TÌM THẤY THÔNG TIN NÀY TRONG TÀI LIỆU."),
            "Hai ngày mỗi tuần [1].",
        ])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(answer.text, "Hai ngày mỗi tuần [1].")
        assistant = chat.plain_sent[0][2]
        self.assertIsInstance(assistant, AIMessage)
        self.assertEqual(assistant.tool_calls[0]["args"], {"query": "Hỏi gì?"})

    def test_blank_without_search_forces_one_search_and_answers(self):
        documents = retriever_for(stored_table()).invoke("x")
        retriever = QueriesRetriever(documents)
        chat = RecordingChat([DirectReply("   "), "Hai ngày mỗi tuần [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(answer.text, "Hai ngày mỗi tuần [1].")
        messages = chat.plain_sent[0]
        assistant = messages[2]
        self.assertEqual(len(assistant.tool_calls), 1)
        self.assertEqual(assistant.tool_calls[0]["args"], {"query": "Hỏi gì?"})
        [tool_message] = tool_messages(messages)
        self.assertEqual(tool_message.tool_call_id, assistant.tool_calls[0]["id"])

    def test_every_tool_call_id_gets_a_tool_message(self):
        documents = retriever_for(stored_table()).invoke("x")
        retriever = QueriesRetriever(documents)
        calls = [
            {"name": SEARCH_TOOL_NAME, "args": {"query": "câu một"}, "id": "call-one"},
            {"name": SEARCH_TOOL_NAME, "args": {"query": "câu hai"}, "id": "call-two"},
        ]
        chat = RecordingChat([ToolCalls(calls), "Đáp [1]."])

        answer_question("Hỏi gì?", retriever, chat)

        messages = chat.plain_sent[0]
        [assistant] = [message for message in messages if isinstance(message, AIMessage)]
        self.assertEqual([call["id"] for call in assistant.tool_calls], ["call-one", "call-two"])
        replied = tool_messages(messages)
        self.assertEqual([message.tool_call_id for message in replied], ["call-one", "call-two"])
        self.assertIn("[1] (a.pdf · trang 1 · Chương 1)", replied[0].content)
        self.assertNotIn("[1] (a.pdf · trang 1 · Chương 1)", replied[1].content)
        self.assertTrue(replied[1].content.strip())

    def test_rewritten_question_is_the_search_query_when_it_differs(self):
        documents = retriever_for(stored_table()).invoke("x")
        retriever = QueriesRetriever(documents)
        chat = RecordingChat([Search("Câu độc lập?"), "Đáp [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Câu độc lập?"])
        self.assertEqual(answer.rewritten_question, "Câu độc lập?")

    def test_empty_index_propagates_from_search_before_plain_reply(self):
        chat = FixedChat("ok")
        table = memory_table()

        with self.assertRaises(EmptyIndexError):
            answer_question("Hỏi gì?", retriever_for(table), chat)

        self.assertEqual(chat.plain_sent, [])

    def test_ollama_down_while_answering_raises_ollama_error(self):
        chat = FixedChat("ok")
        chat.invoke = refuse_connection

        with self.assertRaises(OllamaError) as caught:
            answer_question("Hỏi gì?", retriever_for(stored_table()), chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


class SaysNotFoundTest(unittest.TestCase):
    def test_exact_sentence(self):
        self.assertTrue(says_not_found(NOT_FOUND))

    def test_case_is_ignored(self):
        self.assertTrue(says_not_found("KHÔNG TÌM THẤY THÔNG TIN NÀY TRONG TÀI LIỆU."))

    def test_final_period_is_optional(self):
        self.assertTrue(says_not_found("Không tìm thấy thông tin này trong tài liệu"))

    def test_other_not_found_wording_is_an_answer(self):
        self.assertFalse(says_not_found("Hạn nộp là 15/12 [1]; không tìm thấy người ký trong đoạn [2]."))

    def test_partly_answered_question_keeps_its_answer(self):
        self.assertFalse(says_not_found(
            "Hạn nộp là 15/12 [1]. Về người ký, không tìm thấy thông tin này trong tài liệu."))

    def test_answer_line_then_not_found_line_keeps_its_answer(self):
        self.assertFalse(says_not_found(f"Hạn nộp là 15/12 [1].\n{NOT_FOUND}"))

    def test_note_after_the_sentence_is_still_not_found(self):
        self.assertTrue(says_not_found(f"{NOT_FOUND} Ghi chú thêm [1]."))

    def test_lead_in_on_its_own_line(self):
        self.assertTrue(says_not_found("Theo tài liệu:\nKhông tìm thấy thông tin này trong tài liệu."))

    def test_uncited_partial_answer_keeps_its_answer(self):
        self.assertFalse(says_not_found("Phần A là 5 triệu đồng. Phần B: không tìm thấy thông tin này trong tài liệu."))

    def test_uncited_answer_line_then_not_found_keeps_its_answer(self):
        self.assertFalse(says_not_found("Hạn nộp là 15/12.\nKhông tìm thấy thông tin này trong tài liệu."))

    def test_period_in_the_lead_in_keeps_the_text(self):
        # When unsure, keep the text: the UI warns it has no citation, while dropping it would lose an answer.
        self.assertFalse(says_not_found("TP. HCM: không tìm thấy thông tin này trong tài liệu."))

    def test_citation_right_after_the_sentence(self):
        self.assertTrue(says_not_found("Không tìm thấy thông tin này trong tài liệu [1]."))

    def test_sentence_that_goes_on_is_an_answer(self):
        self.assertFalse(says_not_found(
            "Không tìm thấy thông tin này trong tài liệu, nhưng theo đoạn [2], mức phạt là 5 triệu [2]."))

    def test_answer_is_not_not_found(self):
        self.assertFalse(says_not_found("Nhân viên làm tại nhà hai ngày [1]."))


if __name__ == "__main__":
    unittest.main()
