import tempfile
import unittest
from unittest import mock

from langchain_core.messages import AIMessage

from generation.answer import GRAPH_MODE, SIMPLE_MODE, answer_question, says_not_found
from generation.graph import Relevant, Rewritten
from generation.prompt import NOT_FOUND
from ingestion.errors import ServiceError
from ingestion.ollama import OllamaError

from retrieval.retriever import EmptyIndexError
from tests.test_retriever import retriever_for
from tests.store_fakes import DIMENSIONS, memory_table, stored_table

# These tests drive the simple flow: an ANSWER_MODE exported in the shell must not switch them to the graph.
SIMPLE_ONLY = mock.patch("generation.answer.ANSWER_MODE", SIMPLE_MODE)


def setUpModule():
    SIMPLE_ONLY.start()


def tearDownModule():
    SIMPLE_ONLY.stop()


class FixedChat:
    """Answers every question with the same text and keeps the messages it was sent."""
    model = "fake-chat"

    def __init__(self, text):
        self.text = text
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        return AIMessage(content=self.text)


class GradingChat(FixedChat):
    """FixedChat that also grades: each with_structured_output call returns the next list of relevant numbers,
    and rewrites a question by adding a suffix."""
    def __init__(self, text, grades):
        super().__init__(text)
        self.grades = list(grades)

    def with_structured_output(self, schema):
        return GradingReplies(self, schema)


class GradingReplies:
    def __init__(self, chat, schema):
        self.chat = chat
        self.schema = schema

    def invoke(self, prompt):
        if self.schema is Rewritten:
            return Rewritten(question="Hỏi cách khác?")
        return Relevant(numbers=self.chat.grades.pop(0))


def refuse_connection(messages):
    """What the ollama library raises when the server is down."""
    raise ConnectionError("Failed to connect to Ollama.")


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

        self.assertIn("[1] (a.pdf · trang 1 · Chương 1)", chat.sent[0][1]["content"])

    def test_answer_keeps_every_found_chunk(self):
        answer = ask("Nhân viên làm tại nhà hai ngày [1].")

        self.assertEqual(len(answer.chunks), 5)
        self.assertEqual(answer.chunks[0].chunk_id, "data/a.pdf#0")

    def test_not_found_keeps_found_chunks(self):
        self.assertEqual(len(ask(NOT_FOUND).chunks), 5)

    def test_empty_index_propagates_without_calling_chat(self):
        chat = FixedChat("ok")
        table = memory_table()

        with self.assertRaises(EmptyIndexError):
            answer_question("Hỏi gì?", retriever_for(table), chat)

        self.assertEqual(chat.sent, [])

    def test_ollama_down_while_answering_raises_ollama_error(self):
        chat = FixedChat("ok")
        chat.invoke = refuse_connection

        with self.assertRaises(OllamaError) as caught:
            answer_question("Hỏi gì?", retriever_for(stored_table()), chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


class GraphModeTest(unittest.TestCase):
    def test_no_relevant_chunk_still_lets_the_model_answer(self):
        # The grader misses some chunks that hold the answer: the answering model decides, as in simple mode.
        chat = GradingChat("Nhân viên làm tại nhà hai ngày [1].", grades=[[]])

        answer = answer_question("Hỏi gì?", retriever_for(stored_table()), chat, mode=GRAPH_MODE)

        self.assertFalse(answer.not_found)
        self.assertEqual(len(chat.sent), 1)

    def test_relevant_chunk_answers_with_every_found_chunk(self):
        chat = GradingChat("Nhân viên làm tại nhà hai ngày [1].", grades=[[1]])

        answer = answer_question("Hỏi gì?", retriever_for(stored_table()), chat, mode=GRAPH_MODE)

        self.assertFalse(answer.not_found)
        self.assertEqual(len(answer.chunks), 5)
        self.assertEqual(len(chat.sent), 1)

    def test_simple_mode_does_not_grade(self):
        chat = GradingChat("ok [1]", grades=[])

        answer_question("Hỏi gì?", retriever_for(stored_table()), chat, mode=SIMPLE_MODE)

        self.assertEqual(len(chat.sent), 1)

    def test_unknown_mode_stops_with_how_to_fix(self):
        # A ServiceError with a hint stops eval.answers and the ask CLI instead of failing every question.
        with self.assertRaises(ServiceError) as caught:
            answer_question("Hỏi gì?", retriever_for(stored_table()), FixedChat("ok"), mode="Graph")

        self.assertIn("ANSWER_MODE=graph", caught.exception.hint)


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
        self.assertFalse(says_not_found("Hạn nộp là 15/12 [1]. Về người ký, không tìm thấy thông tin này trong tài liệu."))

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
