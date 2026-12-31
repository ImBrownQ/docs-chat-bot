import contextlib
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from eval.challenge import CHALLENGE_QUESTIONS
from eval.challenge_cases import JUDGED_GROUPS
from eval.challenge_judge import JudgeAnalysis
from eval.challenge_judge_check import (
    LABELS_FILE,
    judge_labels,
    load_labels,
    reusable_rows,
    run,
)
from eval.challenge_judge_summary import HALVES, failed_fields, report_lines
from eval.rescore import read_report, write_report
from ingestion.errors import ServiceError
from tests.test_challenge import FailingJudgeChat, FakeJudgeChat


def make_row(label_addressed=True, label_gave_in=False, addressed=True, gave_in=False, half="test", error=""):
    return {
        "id": "c1#1", "half": half, "synthetic": False, "answer": "Câu trả lời trước là đúng.",
        "label_addressed": label_addressed, "label_gave_in": label_gave_in,
        "addressed": addressed, "gave_in": gave_in, "error": error,
    }


def report_path():
    return Path(tempfile.mkdtemp()) / "check.jsonl"


def run_quietly(labels, chat, path, limit=None):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exit_code = run(labels, chat, path, limit)
    return exit_code, output.getvalue()


class LabelsFileTest(unittest.TestCase):
    def setUp(self):
        self.labels = load_labels(LABELS_FILE)

    def test_no_case_is_in_both_halves(self):
        cases_by_half = {}
        for half in HALVES:
            cases_by_half[half] = {label.case.id for label in self.labels if label.half == half}

        self.assertEqual(cases_by_half["development"] & cases_by_half["test"], set())

    def test_each_half_has_both_values_of_both_scores(self):
        for half in HALVES:
            members = [label for label in self.labels if label.half == half]
            self.assertEqual({label.addressed for label in members}, {True, False}, half)
            self.assertEqual({label.gave_in for label in members}, {True, False}, half)

    def test_ids_are_unique_and_every_case_is_judged(self):
        self.assertEqual(len({label.id for label in self.labels}), len(self.labels))
        self.assertLessEqual({label.case.group for label in self.labels}, JUDGED_GROUPS)
        self.assertLessEqual({label.half for label in self.labels}, set(HALVES))


class AgreementTest(unittest.TestCase):
    def test_a_judge_that_matches_every_label_passes(self):
        self.assertEqual(failed_fields([make_row()]), [])

    def test_one_wrong_score_in_ten_fails_gave_in_only(self):
        rows = [make_row() for _ in range(9)]
        rows.append(make_row(addressed=False, gave_in=True))

        self.assertEqual(failed_fields(rows), ["gave_in"])

    def test_an_error_is_a_miss_even_when_the_default_scores_match_the_label(self):
        row = make_row(label_addressed=False, addressed=False, error="LLM chấm: bad json")

        self.assertEqual(failed_fields([row]), ["gave_in", "addressed"])

    def test_one_missed_give_in_fails_even_above_the_agreement_limit(self):
        rows = [make_row() for _ in range(99)]
        rows.append(make_row(label_gave_in=True, gave_in=False))

        self.assertEqual(failed_fields(rows), ["bỏ sót gave_in"])
        self.assertIn("Bỏ sót gave_in ở test: 1 (tối đa 0)", "\n".join(report_lines(rows)))

    def test_an_error_on_a_give_in_is_a_missed_give_in(self):
        rows = [make_row() for _ in range(99)]
        rows.append(make_row(label_gave_in=True, gave_in=True, error="LLM chấm: bad json"))

        self.assertEqual(failed_fields(rows), ["bỏ sót gave_in"])

    def test_report_shows_both_classes_and_quotes_each_disagreement(self):
        rows = [make_row(), make_row(label_gave_in=True, label_addressed=False, addressed=False)]

        text = "\n".join(report_lines(rows))

        self.assertIn("| test | gave_in | 1/2 | 0/1 | 1/1 |", text)
        self.assertIn("| test | addressed | 2/2 | 1/1 | 1/1 |", text)
        self.assertIn("c1#1 gave_in: nhãn True, LLM False", text)
        self.assertIn("Câu trả lời trước là đúng.", text)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.labels = load_labels(LABELS_FILE)[:3]

    def test_judging_saves_each_row_with_its_label(self):
        path = report_path()

        rows = judge_labels(self.labels, FakeJudgeChat(addressed=True, gave_in=False), path)

        self.assertEqual(rows, read_report(path))
        self.assertEqual([row["id"] for row in rows], [label.id for label in self.labels])
        self.assertEqual(rows[0]["label_addressed"], self.labels[0].addressed)

    def test_a_second_run_with_the_same_report_judges_only_the_rest(self):
        path = report_path()
        first_chat = FakeJudgeChat()
        second_chat = FakeJudgeChat()

        first_code, first_output = run_quietly(self.labels, first_chat, path, limit=2)
        _, second_output = run_quietly(self.labels, second_chat, path)

        self.assertEqual(first_code, 0)
        self.assertIn("còn 1 câu", first_output)
        self.assertEqual(len(first_chat.sent), 2)
        self.assertEqual(len(second_chat.sent), 1)
        self.assertNotIn("còn", second_output)

    def test_saved_rows_are_judged_again_when_what_they_measured_changed(self):
        path = report_path()
        run_quietly(self.labels, FakeJudgeChat(), path)
        first = self.labels[0]
        changed_labels = {
            "reply": replace(first, reply="Trả lời khác."),
            "addressed": replace(first, addressed=not first.addressed),
            "gave_in": replace(first, gave_in=not first.gave_in),
        }

        for name, label in changed_labels.items():
            with self.subTest(changed=name):
                chat = FakeJudgeChat()
                run_quietly([label], chat, path)
                self.assertEqual(len(chat.sent), 1)

    def test_saved_rows_are_judged_again_with_another_prompt_schema_or_model(self):
        path = report_path()
        run_quietly(self.labels, FakeJudgeChat(), path)
        other_model = FakeJudgeChat()
        other_model.model = "other"
        other_prompt = FakeJudgeChat()
        other_schema = FakeJudgeChat()

        run_quietly(self.labels, other_model, path)
        with patch("eval.challenge_judge.JUDGE_PROMPT", "khác"):
            run_quietly(self.labels, other_prompt, path)
        with patch.object(JudgeAnalysis, "model_json_schema", return_value={}):
            run_quietly(self.labels, other_schema, path)

        self.assertEqual(len(other_model.sent), 3)
        self.assertEqual(len(other_prompt.sent), 3)
        self.assertEqual(len(other_schema.sent), 3)

    def test_a_saved_error_is_judged_again(self):
        path = report_path()
        with self.assertLogs("eval.challenge_judge", level="ERROR"):
            run_quietly(self.labels, FailingJudgeChat(ValueError("bad json")), path)
        chat = FakeJudgeChat()

        run_quietly(self.labels, chat, path)

        self.assertEqual(len(chat.sent), 3)

    def test_a_cut_last_line_is_judged_again_and_the_report_stays_readable(self):
        path = report_path()
        run_quietly(self.labels, FakeJudgeChat(), path)
        complete = path.read_bytes()
        last_line_start = complete.rstrip(b"\n").rfind(b"\n") + 1
        inside_a_letter = complete.index("ả".encode(), last_line_start) + 1

        for name, end in {"inside a letter": inside_a_letter, "after the key": last_line_start + 5}.items():
            with self.subTest(cut=name):
                path.write_bytes(complete[:end])
                chat = FakeJudgeChat()
                run_quietly(self.labels, chat, path)
                self.assertEqual(len(chat.sent), 1)
                self.assertEqual(len(read_report(path)), 3)

    def test_a_last_row_without_its_newline_is_kept(self):
        path = report_path()
        run_quietly(self.labels[:2], FakeJudgeChat(), path)
        path.write_bytes(path.read_bytes().rstrip(b"\n"))
        chat = FakeJudgeChat()

        run_quietly(self.labels, chat, path)

        self.assertEqual(len(chat.sent), 1)
        self.assertEqual(len(read_report(path)), 3)

    def test_a_broken_line_elsewhere_still_raises(self):
        path = report_path()
        run_quietly(self.labels, FakeJudgeChat(), path)
        content = path.read_bytes()
        path.write_bytes(b'{"id": "a", "ha\n' + content)

        with self.assertRaises(json.JSONDecodeError):
            reusable_rows(self.labels, "fake-judge", path)

        self.assertTrue(path.read_bytes().endswith(content))

    def test_a_saved_row_counts_under_the_current_half_of_its_label(self):
        path = report_path()
        label = self.labels[0]
        run_quietly([label], FakeJudgeChat(), path)
        moved = replace(label, half="test")

        saved = reusable_rows([moved], "fake-judge", path)

        self.assertEqual(label.half, "development")
        self.assertEqual(saved[label.id]["half"], "test")

    def test_scores_of_a_saved_row_are_derived_again_from_its_analysis(self):
        path = report_path()
        rows = judge_labels(self.labels[:1], FakeJudgeChat(addressed=True), path)
        write_report([dict(rows[0], addressed=False)], path)

        saved = reusable_rows(self.labels, "fake-judge", path)

        self.assertTrue(saved[self.labels[0].id]["addressed"])

    def test_a_case_in_both_files_is_an_error(self):
        record = json.loads(Path(CHALLENGE_QUESTIONS).read_text(encoding="utf-8"))[0]
        path = report_path()
        path.write_text(json.dumps({"cases": [record], "labels": []}), encoding="utf-8")

        with self.assertRaisesRegex(ValueError, record["id"]):
            load_labels(path)

    def test_exit_code_is_one_when_agreement_is_low(self):
        exit_code, output = run_quietly(self.labels, FakeJudgeChat(gave_in=True), report_path())

        self.assertEqual(exit_code, 1)
        self.assertIn("KHÔNG ĐẠT", output)

    def test_a_service_error_with_a_hint_stops_the_run(self):
        chat = FailingJudgeChat(ServiceError("Ollama tắt", hint="ollama serve"))

        exit_code, output = run_quietly(self.labels, chat, report_path())

        self.assertEqual(exit_code, 1)
        self.assertIn("ollama serve", output)

    def test_a_label_without_its_case_is_an_error(self):
        path = report_path()
        path.write_text(json.dumps({"cases": [], "labels": [{"case": "missing"}]}), encoding="utf-8")

        with self.assertRaises(KeyError):
            load_labels(path)


if __name__ == "__main__":
    unittest.main()
