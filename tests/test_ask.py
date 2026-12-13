import contextlib
import io
import tempfile
import unittest

from generation.ask import main, run
from generation.prompt import NOT_FOUND
from ingestion.ollama import OllamaError
from ingestion.store import open_table, replace_source
from tests.test_answer import FixedChat
from tests.test_search import DIMENSIONS, QuestionEmbedder, make_chunk, stored_table, vector_at_rank


class FailingChat:
    def __init__(self, error):
        self.error = error

    def complete(self, messages):
        raise self.error


def run_quietly(chat, table=None):
    if table is None:           # not "table or ...": an empty LanceDB table has len 0, so it is falsy
        table = stored_table()
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exit_code = run("Hỏi gì?", table, QuestionEmbedder(), chat)
    return exit_code, output.getvalue()


class RunTest(unittest.TestCase):
    def test_prints_answer_then_numbered_sources(self):
        exit_code, output = run_quietly(FixedChat("Hai ngày mỗi tuần [1]."))

        self.assertEqual(exit_code, 0)
        self.assertTrue(output.startswith("Hai ngày mỗi tuần [1].\n"))
        self.assertIn("[1] a.pdf · trang 1 · Chương 1\n    Nhân viên làm việc tại nhà hai ngày mỗi tuần.", output)
        self.assertNotIn("⚠", output)

    def test_source_text_is_cut_to_120_characters_on_one_line(self):
        table = open_table(tempfile.mkdtemp(), dimensions=DIMENSIONS)
        long_text = "dòng một\n" + "chữ " * 100
        replace_source(table, [make_chunk(0, long_text)], [vector_at_rank(0)])

        _exit_code, output = run_quietly(FixedChat("x [1]."), table)

        excerpt = output.splitlines()[-1].strip()
        self.assertEqual(excerpt, ("dòng một " + "chữ " * 100)[:120].strip())

    def test_warns_when_answer_has_no_citation(self):
        exit_code, output = run_quietly(FixedChat("Hai ngày mỗi tuần."))

        self.assertEqual(exit_code, 0)
        self.assertIn("⚠ Câu trả lời không có trích dẫn.", output)

    def test_not_found_prints_only_the_sentence(self):
        exit_code, output = run_quietly(FixedChat(f"{NOT_FOUND} Lưu ý: đoạn [1]."))

        self.assertEqual(exit_code, 0)
        self.assertEqual(output, NOT_FOUND + "\n")

    def test_empty_index_prints_message_and_fix(self):
        empty_table = open_table(tempfile.mkdtemp(), dimensions=DIMENSIONS)

        exit_code, output = run_quietly(FixedChat("ok"), empty_table)

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "Chưa có tài liệu nào để hỏi.\nCách sửa: python -m ingestion.index\n")

    def test_ollama_error_prints_message_and_fix(self):
        error = OllamaError("Không kết nối được Ollama.", hint="ollama serve")

        exit_code, output = run_quietly(FailingChat(error))

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "Không kết nối được Ollama.\nCách sửa: ollama serve\n")


class MainTest(unittest.TestCase):
    def test_without_question_prints_usage(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main([])

        self.assertEqual(exit_code, 2)
        self.assertIn('python -m generation.ask "câu hỏi"', output.getvalue())


if __name__ == "__main__":
    unittest.main()
