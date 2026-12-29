import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from generation.ask import main, run
from generation.prompt import NOT_FOUND
from ingestion.ollama import OllamaError
from ingestion.store import replace_source
from tests.store_fakes import make_chunk, memory_table, stored_table, vector_at_rank
from tests.test_answer import FixedChat
from tests.test_generation_rewrite import RecordingChat as ScriptedChat
from tests.test_qa_log import read_lines
from tests.test_retriever import retriever_for


class FailingChat:
    model = "fake-chat"

    def __init__(self, error):
        self.error = error

    def invoke(self, messages):
        raise self.error


def temporary_log_path():
    return Path(tempfile.mkdtemp()) / "qa.jsonl"


def run_quietly(chat, table=None, log_path=None, question="Hỏi gì?"):
    if table is None:
        table = stored_table()
    if log_path is None:
        log_path = temporary_log_path()
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exit_code = run(question, retriever_for(table), chat, log_path)
    return exit_code, output.getvalue()


class RunTest(unittest.TestCase):
    def test_prints_answer_then_numbered_sources(self):
        exit_code, output = run_quietly(FixedChat("Hai ngày mỗi tuần [1]."))

        self.assertEqual(exit_code, 0)
        self.assertTrue(output.startswith("Hai ngày mỗi tuần [1].\n"))
        self.assertIn("[1] a.pdf · trang 1 · Chương 1\n    Nhân viên làm việc tại nhà hai ngày mỗi tuần.", output)
        self.assertNotIn("⚠", output)

    def test_source_text_is_cut_to_120_characters_on_one_line(self):
        table = memory_table()
        long_text = "dòng một\n" + "chữ " * 100
        replace_source(table, [make_chunk(0, long_text)], [vector_at_rank(0)])

        _exit_code, output = run_quietly(FixedChat("x [1]."), table)

        excerpt = output.splitlines()[-1].strip()
        self.assertEqual(excerpt, ("dòng một " + "chữ " * 100)[:120].strip())

    def test_small_talk_prints_reply_without_sources_or_warning(self):
        chat = ScriptedChat(["SOCIAL", "NEUTRAL", "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu."])

        exit_code, output = run_quietly(chat, question="hi")

        self.assertEqual(exit_code, 0)
        self.assertEqual(output, "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu.\n")
        self.assertNotIn("Nguồn:", output)
        self.assertNotIn("⚠", output)

    def test_warns_when_answer_has_no_citation(self):
        exit_code, output = run_quietly(FixedChat("Hai ngày mỗi tuần."))

        self.assertEqual(exit_code, 0)
        self.assertIn("⚠ Câu trả lời không có trích dẫn.", output)

    def test_not_found_prints_only_the_sentence(self):
        exit_code, output = run_quietly(FixedChat(f"{NOT_FOUND} Lưu ý: đoạn [1]."))

        self.assertEqual(exit_code, 0)
        self.assertEqual(output, NOT_FOUND + "\n")

    def test_empty_index_prints_message_and_fix(self):
        empty_table = memory_table()

        exit_code, output = run_quietly(FixedChat("ok"), empty_table)

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "Chưa có tài liệu nào để hỏi.\nCách sửa: python -m ingestion.index\n")

    def test_empty_index_small_talk_answers_and_exits_zero(self):
        empty_table = memory_table()
        chat = ScriptedChat(["SOCIAL", "NEUTRAL", "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu."])

        exit_code, output = run_quietly(chat, empty_table, question="hi")

        self.assertEqual(exit_code, 0)
        self.assertEqual(output, "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu.\n")

    def test_empty_index_document_question_still_exits_one(self):
        empty_table = memory_table()

        exit_code, output = run_quietly(FixedChat("ok"), empty_table, question="Làm tại nhà mấy ngày?")

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "Chưa có tài liệu nào để hỏi.\nCách sửa: python -m ingestion.index\n")

    def test_ollama_error_prints_message_and_fix(self):
        error = OllamaError("Không kết nối được Ollama.", hint="ollama serve")

        exit_code, output = run_quietly(FailingChat(error))

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "Không kết nối được Ollama.\nCách sửa: ollama serve\n")


class LogTest(unittest.TestCase):
    def test_answer_is_logged(self):
        log_path = temporary_log_path()

        run_quietly(FixedChat("Hai ngày mỗi tuần [1]."), log_path=log_path)

        [record] = read_lines(log_path)
        self.assertEqual((record["type"], record["channel"]), ("answer", "cli"))
        self.assertEqual((record["question"], record["answer"]), ("Hỏi gì?", "Hai ngày mỗi tuần [1]."))
        self.assertEqual(len(record["citations"]), 1)

    def test_error_is_logged(self):
        log_path = temporary_log_path()

        run_quietly(FailingChat(OllamaError("Không kết nối được Ollama.")), log_path=log_path)

        [record] = read_lines(log_path)
        self.assertEqual(record["error"], "Không kết nối được Ollama.")


class MainTest(unittest.TestCase):
    def test_without_question_prints_usage(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main([])

        self.assertEqual(exit_code, 2)
        self.assertIn('python -m generation.ask "câu hỏi"', output.getvalue())


if __name__ == "__main__":
    unittest.main()
