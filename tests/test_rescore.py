import json
import unittest

from eval.answer_metrics import OUT_OF_SCOPE
from eval.question import Question, save_questions
from eval.judge import JUDGED_KINDS, Verdict
from eval.rescore import EXIT_FAILED, judge_rows, parse_arguments, rescore_rows, rescored_path, run, write_report
from ingestion.ollama import OllamaError
from generation.prompt import NOT_FOUND
from tests.test_answers import quietly, temporary_path
from tests.test_qa_log import read_lines


def table_question():
    return Question(id="t1", question="GH-NV bao nhiêu chuyến?", answer="Số chuyến: 24", source="a.pdf",
                    evidence=["Số chuyến", "GH-NV", "24"], kind="table_row", requires="text",
                    answer_evidence=["24"])


def out_of_scope_question():
    return Question(id="o1", question="Thời tiết?", answer="", source="", evidence=[], kind=OUT_OF_SCOPE,
                    requires="text")


def old_row(identifier, answer, kind="table_row", not_found=False, error=""):
    """A row as eval.answers wrote it before answer_evidence existed."""
    in_scope = kind != OUT_OF_SCOPE
    return {"id": identifier, "question": "?", "kind": kind, "requires": "text", "seconds": 2.0, "error": error,
            "answer": answer, "cited": None if not_found else True, "not_found": not_found,
            "retrieved": True if in_scope else None, "answer_evidence": 0.3 if in_scope else None,
            "answer_correct": not_found if not in_scope else False,
            "cited_right_source": (not not_found) if in_scope else None}


def note_question():
    return Question(id="n1", question="Có lưu ý gì?", answer="Chốt dữ liệu trước tuần 51.", source="a.pdf",
                    evidence=["Chốt dữ liệu trước tuần 51."], kind="note", requires="text")


QUESTIONS = {"t1": table_question(), "o1": out_of_scope_question(), "n1": note_question()}


class FixedJudge:
    """Says the same verdict every time and keeps what it was asked."""
    model = "fake-judge"

    def __init__(self, correct):
        self.correct = correct
        self.sent = []

    def with_structured_output(self, schema):
        assert schema is Verdict
        return self

    def invoke(self, messages):
        self.sent.append(messages)
        return Verdict(correct=self.correct)


class RescoreRowsTest(unittest.TestCase):
    def test_table_answer_is_scored_on_the_asked_values(self):
        row = rescore_rows([old_row("t1", "Có 24 chuyến [1].")], QUESTIONS)[0]

        self.assertTrue(row["answer_correct"])
        self.assertEqual(row["answer_evidence"], 1.0)

    def test_retrieval_is_kept_as_measured(self):
        old = old_row("t1", "Có 24 chuyến [1].")
        old["retrieved"] = False

        self.assertFalse(rescore_rows([old], QUESTIONS)[0]["retrieved"])

    def test_lowercase_not_found_becomes_not_found(self):
        old = old_row("t1", "Dựa trên tài liệu, không tìm thấy thông tin này trong tài liệu. Lưu ý 24 [1].")

        row = rescore_rows([old], QUESTIONS)[0]

        self.assertTrue(row["not_found"])
        self.assertIsNone(row["cited"])
        self.assertFalse(row["cited_right_source"])
        self.assertFalse(row["answer_correct"])          # the 24 in the dropped note does not count
        self.assertEqual(row["answer_evidence"], 0.0)

    def test_out_of_scope_lowercase_not_found_is_correct(self):
        old = old_row("o1", "Xin lỗi, không tìm thấy thông tin này trong tài liệu.", kind=OUT_OF_SCOPE)

        row = rescore_rows([old], QUESTIONS)[0]

        self.assertTrue(row["answer_correct"])
        self.assertIsNone(row["answer_evidence"])

    def test_new_not_found_row_looks_like_a_fresh_run(self):
        old = old_row("o1", "Xin lỗi, không tìm thấy thông tin này trong tài liệu [1].", kind=OUT_OF_SCOPE)
        in_scope = old_row("t1", "Dựa trên tài liệu, không tìm thấy thông tin này trong tài liệu.\nLưu ý 24 [1].")

        rows = rescore_rows([old, in_scope], QUESTIONS)

        for row in rows:
            self.assertIsNone(row["cited"])
            self.assertEqual(row["answer"], NOT_FOUND)

    def test_error_row_is_unchanged(self):
        old = old_row("t1", "", error="timeout")
        old.update(answer_correct=None, answer_evidence=None, retrieved=None)

        self.assertEqual(rescore_rows([old], QUESTIONS)[0], dict(old, judge_correct=None))

    def test_unknown_question_stops(self):
        with self.assertRaises(KeyError):
            rescore_rows([old_row("gone", "24 [1].")], QUESTIONS)

    def test_old_row_is_not_changed(self):
        old = old_row("t1", "Có 24 chuyến [1].")

        rescore_rows([old], QUESTIONS)

        self.assertFalse(old["answer_correct"])


class BrokenJudge(FixedJudge):
    """Fails on the first question it is asked, then answers."""
    def __init__(self, error):
        super().__init__(True)
        self.error = error

    def invoke(self, messages):
        self.sent.append(messages)
        if len(self.sent) == 1:
            raise self.error
        return Verdict(correct=True)


class JudgeRowsTest(unittest.TestCase):
    def test_one_failed_verdict_leaves_only_that_row_unjudged(self):
        rows = rescore_rows([old_row("n1", "Chốt dữ liệu [1].", kind="note"),
                             old_row("n1", "Chốt dữ liệu tuần 51 [1].", kind="note")], QUESTIONS)

        judged = quietly(judge_rows, rows, QUESTIONS, BrokenJudge(ValueError("bad json")))[0]

        self.assertEqual([row["judge_correct"] for row in judged], [None, True])

    def test_only_note_and_summary_are_judged(self):
        judge = FixedJudge(True)
        rows = rescore_rows([old_row("n1", "Phải chốt dữ liệu mẫu trước tuần 51 [1].", kind="note"),
                             old_row("t1", "Có 24 chuyến [1].")], QUESTIONS)

        judged = judge_rows(rows, QUESTIONS, judge)

        self.assertEqual(JUDGED_KINDS, {"note", "summary"})
        self.assertTrue(judged[0]["judge_correct"])
        self.assertIsNone(judged[1]["judge_correct"])
        self.assertEqual(len(judge.sent), 1)

    def test_judge_sees_question_expected_answer_and_answer(self):
        judge = FixedJudge(False)
        rows = rescore_rows([old_row("n1", "Phải chốt dữ liệu [1].", kind="note")], QUESTIONS)

        judged = judge_rows(rows, QUESTIONS, judge)

        user_message = judge.sent[0][-1]["content"]
        self.assertIn("Có lưu ý gì?", user_message)
        self.assertIn("Chốt dữ liệu trước tuần 51.", user_message)
        self.assertIn("Phải chốt dữ liệu [1].", user_message)
        self.assertFalse(judged[0]["judge_correct"])

    def test_not_found_is_wrong_without_asking(self):
        judge = FixedJudge(True)
        rows = rescore_rows([old_row("n1", NOT_FOUND, kind="note", not_found=True)], QUESTIONS)

        judged = judge_rows(rows, QUESTIONS, judge)

        self.assertFalse(judged[0]["judge_correct"])
        self.assertEqual(judge.sent, [])

    def test_error_row_is_not_judged(self):
        old = old_row("n1", "", kind="note", error="timeout")

        judged = judge_rows([old], QUESTIONS, FixedJudge(True))

        self.assertIsNone(judged[0]["judge_correct"])


class RunTest(unittest.TestCase):
    def test_writes_rescored_report_and_prints_summary(self):
        report = temporary_path("answers-x.jsonl")
        report.write_text(json.dumps(old_row("t1", "Có 24 chuyến [1].")) + "\n", encoding="utf-8")
        questions_file = temporary_path("questions.json")
        save_questions([table_question()], questions_file)

        output = quietly(run, report, [questions_file])[1]

        rows = read_lines(rescored_path(report))
        self.assertTrue(rows[0]["answer_correct"])
        self.assertIsNone(rows[0]["judge_correct"])
        self.assertIn("| trong tài liệu | 1 | 1/1 | 1/1 |", output)
        self.assertIn(str(rescored_path(report)), output)

    def test_judge_adds_a_table_of_its_own(self):
        report = temporary_path("answers-x.jsonl")
        report.write_text(json.dumps(old_row("n1", "Phải chốt dữ liệu [1].", kind="note")) + "\n", encoding="utf-8")
        questions_file = temporary_path("questions.json")
        save_questions([note_question()], questions_file)

        output = quietly(run, report, [questions_file], FixedJudge(True))[1]

        self.assertTrue(read_lines(rescored_path(report))[0]["judge_correct"])
        self.assertIn("| note | 1/1 |", output)
        self.assertIn("fake-judge", output)

    def test_judge_server_down_keeps_the_string_rescore(self):
        report = temporary_path("answers-x.jsonl")
        report.write_text(json.dumps(old_row("n1", "Phải chốt dữ liệu [1].", kind="note")) + "\n", encoding="utf-8")
        questions_file = temporary_path("questions.json")
        save_questions([note_question()], questions_file)
        down = OllamaError("Không kết nối được Ollama.", hint="ollama serve")

        exit_code, output = quietly(run, report, [questions_file], BrokenJudge(down))

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("Cách sửa: ollama serve", output)
        self.assertEqual(len(read_lines(rescored_path(report))), 1)

    def test_report_folder_is_created(self):
        path = temporary_path("missing") / "reports" / "r.jsonl"

        write_report([{"id": "a"}], path)

        self.assertEqual(read_lines(path), [{"id": "a"}])

    def test_report_of_other_questions_says_which_are_missing(self):
        report = temporary_path("answers-x.jsonl")
        report.write_text(json.dumps(old_row("custom-1", "24 [1].")) + "\n", encoding="utf-8")
        questions_file = temporary_path("questions.json")
        save_questions([table_question()], questions_file)

        exit_code, output = quietly(run, report, [questions_file])

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("custom-1", output)
        self.assertIn("--questions", output)

    def test_questions_option_like_eval_answers(self):
        self.assertEqual(parse_arguments(["r.jsonl"]).questions, None)
        self.assertEqual(parse_arguments(["r.jsonl", "--questions", "a.json", "--questions", "b.json"]).questions,
                         ["a.json", "b.json"])

    def test_rescored_name_sits_next_to_the_report(self):
        report = temporary_path("answers-x.jsonl")

        self.assertEqual(rescored_path(report), report.with_name("answers-x-rescored.jsonl"))


if __name__ == "__main__":
    unittest.main()
