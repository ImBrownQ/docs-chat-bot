import contextlib
import io
import tempfile
import unittest
from unittest import mock
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage

from eval.answers import EXIT_FAILED, EXIT_OK, answer_all, report_path_at, run
from eval.question import Question, save_questions
from ingestion.ollama import OllamaError
from ingestion.settings import SIMPLE_MODE

from tests.test_answer import FixedChat
from tests.test_ask import FailingChat
from tests.test_qa_log import read_lines
from tests.test_retriever import retriever_for
from tests.store_fakes import DIMENSIONS, memory_table, stored_table

# These tests drive the simple flow: an ANSWER_MODE exported in the shell must not switch them to the graph.
SIMPLE_ONLY = mock.patch("generation.answer.ANSWER_MODE", SIMPLE_MODE)


def setUpModule():
    SIMPLE_ONLY.start()


def tearDownModule():
    SIMPLE_ONLY.stop()


def make_question(identifier):
    return Question(id=identifier, question="Làm tại nhà mấy ngày?", answer="Hai ngày", source="a.pdf",
                    evidence=["hai ngày"], kind="note", requires="text")


class FailOnSecond:
    """Times out on the second question only."""
    model = "fake-chat"

    def __init__(self):
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        if self.calls == 2:
            raise TimeoutError("read timed out")
        return AIMessage(content="Hai ngày [1].")


def store_and_retriever(table):
    return table, retriever_for(table)


def quietly(function, *arguments):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        result = function(*arguments)
    return result, output.getvalue()


def temporary_path(name):
    return Path(tempfile.mkdtemp()) / name


class AnswerAllTest(unittest.TestCase):
    def test_writes_one_scored_row_per_question(self):
        report_path = temporary_path("answers.jsonl")
        questions = [make_question("q1"), make_question("q2")]

        rows, output = quietly(answer_all, questions, retriever_for(stored_table()),
                               FixedChat("Hai ngày [1]."), report_path)

        self.assertEqual([row["id"] for row in read_lines(report_path)], ["q1", "q2"])
        self.assertEqual(rows, read_lines(report_path))
        self.assertTrue(rows[0]["answer_correct"])
        self.assertIn("1/2 q1", output)

    def test_one_failed_question_does_not_stop_the_run(self):
        report_path = temporary_path("answers.jsonl")
        questions = [make_question("q1"), make_question("q2"), make_question("q3")]

        with self.assertLogs("eval.answers", level="ERROR"):
            rows, _output = quietly(answer_all, questions, retriever_for(stored_table()),
                                    FailOnSecond(), report_path)

        self.assertEqual([row["error"] for row in rows], ["", "read timed out", ""])

    def test_ollama_error_without_fix_fails_only_that_question(self):
        failure = OllamaError("Ollama báo lỗi 500: model runner crashed")

        with self.assertLogs("eval.answers", level="ERROR"):
            rows, _output = quietly(answer_all, [make_question("q1")], retriever_for(stored_table()),
                                    FailingChat(failure), temporary_path("answers.jsonl"))

        self.assertEqual(rows[0]["error"], "Ollama báo lỗi 500: model runner crashed")

    def test_ollama_error_stops_the_run(self):
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")

        with self.assertRaises(OllamaError):
            quietly(answer_all, [make_question("q1")], retriever_for(stored_table()),
                    FailingChat(failure), temporary_path("answers.jsonl"))


class RunTest(unittest.TestCase):
    def save(self, questions):
        path = temporary_path("questions.json")
        save_questions(questions, path)
        return path

    def test_limit_keeps_the_first_questions_of_all_files(self):
        first_file = self.save([make_question("a1"), make_question("a2")])
        second_file = self.save([make_question("b1")])
        report_path = temporary_path("answers.jsonl")

        exit_code, output = quietly(run, [first_file, second_file], 2, *store_and_retriever(stored_table()),
                                    FixedChat("Hai ngày [1]."), report_path)

        self.assertEqual(exit_code, EXIT_OK)
        self.assertEqual([row["id"] for row in read_lines(report_path)], ["a1", "a2"])
        self.assertIn("| trong tài liệu | 2 |", output)
        self.assertIn(str(report_path), output)

    def test_ollama_down_prints_fix_and_fails(self):
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")
        questions_file = self.save([make_question("a1")])

        exit_code, output = quietly(run, [questions_file], None, *store_and_retriever(stored_table()),
                                    FailingChat(failure), temporary_path("answers.jsonl"))

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("Không kết nối được Ollama.\nCách sửa: ollama serve", output)

    def test_empty_store_prints_fix_and_fails(self):
        questions_file = self.save([make_question("a1")])
        empty_table = memory_table()

        exit_code, output = quietly(run, [questions_file], None, *store_and_retriever(empty_table),
                                    FixedChat("x"), temporary_path("answers.jsonl"))

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("Cách sửa: python -m ingestion.index", output)


class ReportPathTest(unittest.TestCase):
    def test_runs_a_few_seconds_apart_get_their_own_files(self):
        first = report_path_at(datetime(2026, 12, 17, 16, 7, 1))
        second = report_path_at(datetime(2026, 12, 17, 16, 7, 9))

        self.assertNotEqual(first, second)
        self.assertEqual(first.name, "answers-2026-12-17-160701.jsonl")


if __name__ == "__main__":
    unittest.main()
