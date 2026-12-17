import tempfile
import unittest

from langchain_core.messages import AIMessage

from generation.answer import answer_question
from generation.prompt import NOT_FOUND
from ingestion.ollama import OllamaError
from ingestion.store import open_table
from retrieval.search import EmptyIndexError
from tests.test_retriever import retriever_for
from tests.test_search import DIMENSIONS, stored_table


class FixedChat:
    """Answers every question with the same text and keeps the messages it was sent."""
    model = "fake-chat"

    def __init__(self, text):
        self.text = text
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        return AIMessage(content=self.text)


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
        table = open_table(tempfile.mkdtemp(), dimensions=DIMENSIONS)

        with self.assertRaises(EmptyIndexError):
            answer_question("Hỏi gì?", retriever_for(table), chat)

        self.assertEqual(chat.sent, [])

    def test_ollama_down_while_answering_raises_ollama_error(self):
        chat = FixedChat("ok")
        chat.invoke = refuse_connection

        with self.assertRaises(OllamaError) as caught:
            answer_question("Hỏi gì?", retriever_for(stored_table()), chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


if __name__ == "__main__":
    unittest.main()
