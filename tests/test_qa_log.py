import json
import tempfile
import unittest
from pathlib import Path

from generation.answer import Answer
from generation.qa_log import answer_record, append_record, rating_record
from ingestion.settings import CHAT_MODEL
from tests.test_search import make_chunk


def read_lines(path):
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


class AnswerRecordTest(unittest.TestCase):
    def test_answer_fields_and_citations_without_text(self):
        chunk = make_chunk(0, "Nhân viên làm việc tại nhà hai ngày mỗi tuần.")
        answer = Answer(text="Hai ngày [1].", citations=((1, chunk),), cited=True, not_found=False,
                        chunks=(chunk,))

        record = answer_record("Làm tại nhà mấy ngày?", "ui", answer=answer)

        self.assertEqual(record["type"], "answer")
        self.assertEqual(len(record["id"]), 32)
        self.assertTrue(record["time"])
        self.assertEqual(record["channel"], "ui")
        self.assertEqual(record["model"], CHAT_MODEL)
        self.assertEqual(record["question"], "Làm tại nhà mấy ngày?")
        self.assertEqual(record["answer"], "Hai ngày [1].")
        self.assertEqual((record["cited"], record["not_found"], record["error"]), (True, False, ""))
        expected_citation = {"n": 1, "chunk_id": chunk.chunk_id, "source": chunk.source,
                             "pages": list(chunk.pages), "heading_path": list(chunk.heading_path)}
        self.assertEqual(record["citations"], [expected_citation])

    def test_error_record_has_no_answer(self):
        record = answer_record("Hỏi gì?", "cli", error="Không kết nối được Ollama.")

        self.assertEqual(record["error"], "Không kết nối được Ollama.")
        self.assertEqual(record["answer"], "")
        self.assertEqual(record["citations"], [])

    def test_each_record_gets_its_own_id(self):
        first = answer_record("a", "ui", error="x")
        second = answer_record("a", "ui", error="x")

        self.assertNotEqual(first["id"], second["id"])


class RatingRecordTest(unittest.TestCase):
    def test_rating_points_to_the_answer(self):
        record = rating_record("abc", "up")

        self.assertEqual((record["type"], record["id"], record["rating"]), ("rating", "abc", "up"))
        self.assertTrue(record["time"])


class AppendRecordTest(unittest.TestCase):
    def test_appends_one_readable_line_per_record(self):
        path = Path(tempfile.mkdtemp()) / "logs" / "qa.jsonl"      # parent folder does not exist yet

        append_record(answer_record("Câu một", "cli", error="x"), path)
        append_record(rating_record("abc", "down"), path)

        self.assertEqual([record["type"] for record in read_lines(path)], ["answer", "rating"])
        self.assertIn("Câu một", path.read_text(encoding="utf-8"))

    def test_write_failure_is_logged_not_raised(self):
        not_a_folder = Path(tempfile.mkdtemp()) / "file.txt"
        not_a_folder.write_text("x")

        with self.assertLogs("generation.qa_log", level="ERROR"):
            append_record(rating_record("abc", "up"), not_a_folder / "qa.jsonl")


if __name__ == "__main__":
    unittest.main()
