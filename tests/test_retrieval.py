import json
import unittest

from eval.answer_metrics import OUT_OF_SCOPE
from eval.question import Question, save_questions
from eval.retrieval import EXIT_FAILED, EXIT_OK, compare_lines, measure_all, retrieval_lines, run
from ingestion.ollama import OllamaError
from tests.store_fakes import memory_table, stored_table
from tests.test_answers import quietly, temporary_path
from tests.test_qa_log import read_lines
from tests.test_retriever import retriever_for


def make_question(identifier, evidence, kind="note", requires="text"):
    return Question(id=identifier, question="Làm tại nhà mấy ngày?", answer="", source="a.pdf",
                    evidence=evidence, kind=kind, requires=requires)


class FailingRetriever:
    def __init__(self, error):
        self.error = error

    def invoke(self, question):
        raise self.error


class FailOnSecond:
    """Searches like the real store, except the second question fails."""
    def __init__(self, error):
        self.retriever = retriever_for(stored_table())
        self.error = error
        self.calls = 0

    def invoke(self, question):
        self.calls += 1
        if self.calls == 2:
            raise self.error
        return self.retriever.invoke(question)


class MeasureAllTest(unittest.TestCase):
    def test_one_failed_search_fails_only_that_question(self):
        questions = [make_question(name, ["hai ngày"]) for name in ("q1", "q2", "q3")]
        report = temporary_path("r.jsonl")

        rows = quietly(measure_all, questions, FailOnSecond(TimeoutError("read timed out")), report)[0]

        self.assertEqual([row["retrieved"] for row in rows], [True, None, True])
        self.assertEqual(rows[1]["error"], "read timed out")
        self.assertEqual(len(read_lines(report)), 3)

    def test_one_row_per_question_with_evidence(self):
        questions = [make_question("q1", ["hai ngày"]), make_question("q2", ["ba ngày"]),
                     make_question("chart", []), make_question("oos", [], kind=OUT_OF_SCOPE)]

        rows = quietly(measure_all, questions, retriever_for(stored_table()), temporary_path("r.jsonl"))[0]

        self.assertEqual([row["id"] for row in rows], ["q1", "q2"])
        self.assertEqual([row["retrieved"] for row in rows], [True, False])
        self.assertEqual(len(rows[0]["chunk_ids"]), 5)
        self.assertEqual((rows[0]["kind"], rows[0]["requires"]), ("note", "text"))

    def test_case_is_ignored_like_eval_answers(self):
        rows = quietly(measure_all, [make_question("q1", ["NHÂN VIÊN"])], retriever_for(stored_table()),
                       temporary_path("r.jsonl"))[0]

        self.assertTrue(rows[0]["retrieved"])


def row(identifier, retrieved, chunk_ids=("a#0",), kind="note", requires="text"):
    return {"id": identifier, "kind": kind, "requires": requires, "retrieved": retrieved,
            "chunk_ids": list(chunk_ids)}


class LinesTest(unittest.TestCase):
    def test_tables_by_requires_and_kind(self):
        rows = [row("a", True), row("b", False, kind="table_row"), row("c", True, requires="ocr")]

        lines = retrieval_lines(rows)

        self.assertIn("| tất cả | 3 | 2/3 |", lines)
        self.assertIn("| ocr | 1 | 1/1 |", lines)
        self.assertIn("| table_row | 1 | 0/1 |", lines)

    def test_compare_lists_gained_and_lost_questions(self):
        before = [row("a", True), row("b", False), row("c", True, chunk_ids=("x#1",))]
        after = [row("a", False), row("b", True), row("c", True, chunk_ids=("x#2",))]

        lines = compare_lines(before, after)

        self.assertIn("Thêm (1): b", lines)
        self.assertIn("Mất (1): a", lines)
        self.assertIn("Top-5 khác: 1/3 câu", lines)    # only c changed its chunks

    def test_compare_does_not_count_a_failed_question_as_lost(self):
        lines = compare_lines([row("a", True)], [row("a", None, chunk_ids=())])

        self.assertIn("Mất (0): ", lines)

    def test_compare_skips_questions_missing_on_one_side(self):
        lines = compare_lines([row("a", True)], [row("a", True), row("new", True)])

        self.assertIn("Top-5 khác: 0/1 câu", lines)


class RunTest(unittest.TestCase):
    def save(self, questions):
        path = temporary_path("questions.json")
        save_questions(questions, path)
        return path

    def test_writes_report_and_compares(self):
        questions_file = self.save([make_question("q1", ["hai ngày"])])
        previous = temporary_path("retrieval-old.jsonl")
        previous.write_text(json.dumps(row("q1", False)) + "\n", encoding="utf-8")
        report = temporary_path("retrieval-new.jsonl")

        exit_code, output = quietly(run, [questions_file], retriever_for(stored_table()), report, previous)

        self.assertEqual(exit_code, EXIT_OK)
        self.assertTrue(read_lines(report)[0]["retrieved"])
        self.assertIn("Thêm (1): q1", output)
        self.assertIn(str(report), output)

    def test_ollama_down_prints_fix_and_fails(self):
        questions_file = self.save([make_question("q1", ["hai ngày"])])
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")

        exit_code, output = quietly(run, [questions_file], FailingRetriever(failure),
                                    temporary_path("r.jsonl"), None)

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("Cách sửa: ollama serve", output)

    def test_rows_measured_before_ollama_went_down_are_kept(self):
        questions_file = self.save([make_question("q1", ["hai ngày"]), make_question("q2", ["hai ngày"])])
        down = OllamaError("Không kết nối được Ollama.", hint="ollama serve")
        report = temporary_path("r.jsonl")

        exit_code = quietly(run, [questions_file], FailOnSecond(down), report, None)[0]

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertEqual([row["id"] for row in read_lines(report)], ["q1"])

    def test_empty_store_prints_fix_and_fails(self):
        questions_file = self.save([make_question("q1", ["hai ngày"])])

        exit_code, output = quietly(run, [questions_file], retriever_for(memory_table()),
                                    temporary_path("r.jsonl"), None)

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("Cách sửa: python -m ingestion.index", output)


if __name__ == "__main__":
    unittest.main()
