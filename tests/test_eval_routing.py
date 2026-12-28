import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from eval.question import Question, save_questions
from eval.routing import (
    EVAL_GROUP,
    ROUTING_QUESTIONS,
    RoutingQuestion,
    group_lines,
    load_all,
    load_eval_questions,
    load_routing_questions,
    measure_all,
    median_seconds,
    report_lines,
    run,
    wrong_lines,
)
from ingestion.ollama import OllamaError
from tests.test_generation_rewrite import RecordingChat


def temporary_path(name):
    return Path(tempfile.mkdtemp()) / name


def save_routing_questions(records):
    path = temporary_path("routing_questions.json")
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    return path


def make_question(identifier):
    return Question(id=identifier, question=f"Câu hỏi {identifier}?", answer="", source="a.pdf",
                    evidence=["x"], kind="note", requires="text")


def quietly(function, *arguments):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        result = function(*arguments)
    return result, output.getvalue()


def row(group, question, expected, predicted):
    return {"group": group, "question": question, "expected": expected, "predicted": predicted,
            "correct": expected == predicted, "seconds": 1.0}


class LoadTest(unittest.TestCase):
    def test_load_routing_questions_reads_question_label_and_group(self):
        path = save_routing_questions([
            {"question": "hi", "label": "CHAT", "group": "xã giao"},
            {"question": "ai duyệt?", "label": "SEARCH", "group": "nối tiếp"},
        ])

        questions = load_routing_questions(path)

        self.assertEqual(questions, [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp"),
        ])

    def test_eval_questions_are_all_expected_to_search(self):
        path = temporary_path("questions.json")
        save_questions([make_question("q1"), make_question("q2")], path)

        questions = load_eval_questions([path])

        self.assertEqual(questions, [
            RoutingQuestion(question="Câu hỏi q1?", label="SEARCH", group=EVAL_GROUP),
            RoutingQuestion(question="Câu hỏi q2?", label="SEARCH", group=EVAL_GROUP),
        ])

    def test_limit_keeps_the_first_questions_across_both_sets(self):
        routing_path = save_routing_questions([
            {"question": "hi", "label": "CHAT", "group": "xã giao"},
            {"question": "có", "label": "SEARCH", "group": "dễ nhầm"},
        ])
        eval_path = temporary_path("questions.json")
        save_questions([make_question("q1")], eval_path)

        questions = load_all(routing_path, [eval_path], limit=2)

        self.assertEqual([question.question for question in questions], ["hi", "có"])

    def test_committed_routing_questions_match_the_plan(self):
        questions = load_routing_questions(ROUTING_QUESTIONS)

        counts = {}
        for question in questions:
            counts[question.group] = counts.get(question.group, 0) + 1
        self.assertEqual(len(questions), 63)
        self.assertEqual(counts, {"xã giao": 25, "nối tiếp": 13, "dễ nhầm": 15, "câu lai": 10})
        for question in questions:
            expected = "CHAT" if question.group == "xã giao" else "SEARCH"
            self.assertEqual(question.label, expected, question.question)

    def test_committed_eval_sets_have_248_questions(self):
        questions = load_eval_questions()

        self.assertEqual(len(questions), 248)
        self.assertTrue(all(question.label == "SEARCH" for question in questions))
        self.assertTrue(all(question.group == EVAL_GROUP for question in questions))


class MeasureTest(unittest.TestCase):
    def test_measures_each_question_with_the_model_in_order(self):
        chat = RecordingChat(["CHAT", "SEARCH", "SEARCH"])
        questions = [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp"),
            RoutingQuestion(question="có", label="CHAT", group="dễ nhầm"),
        ]

        rows = measure_all(questions, chat)

        self.assertEqual([row["predicted"] for row in rows], ["CHAT", "SEARCH", "SEARCH"])
        self.assertEqual([row["correct"] for row in rows], [True, True, False])
        self.assertEqual([messages[1]["content"] for messages in chat.sent],
                         ["Tin nhắn: hi", "Tin nhắn: ai duyệt?", "Tin nhắn: có"])

    def test_median_seconds_is_the_middle_value(self):
        rows = [{"seconds": 1.0}, {"seconds": 3.0}, {"seconds": 2.0}]

        self.assertEqual(median_seconds(rows), 2.0)

    def test_error_without_hint_fails_only_that_question_and_shows_its_error(self):
        chat = RecordingChat(["CHAT", TimeoutError("read timed out"), "SEARCH"])
        questions = [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp"),
            RoutingQuestion(question="có", label="SEARCH", group="dễ nhầm"),
        ]

        with self.assertLogs("eval.routing", level="ERROR"):
            rows = measure_all(questions, chat)

        self.assertEqual(len(rows), 3)
        self.assertEqual([row["correct"] for row in rows], [True, False, True])
        self.assertEqual(rows[0]["error"], "")
        self.assertEqual(rows[1]["error"], "read timed out")
        self.assertEqual(group_lines(rows), [
            "| nhóm | đúng |",
            "|---|---|",
            "| xã giao | 1/1 |",
            "| nối tiếp | 0/1 |",
            "| dễ nhầm | 1/1 |",
        ])
        self.assertIn("- [nối tiếp] ai duyệt? → lỗi: read timed out (mong đợi SEARCH)", report_lines(rows))

    def test_service_error_without_hint_fails_only_that_question(self):
        failure = OllamaError("Ollama báo lỗi 500: model runner crashed")
        chat = RecordingChat([failure, "SEARCH"])
        questions = [
            RoutingQuestion(question="có", label="SEARCH", group="dễ nhầm"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp"),
        ]

        with self.assertLogs("eval.routing", level="ERROR"):
            rows = measure_all(questions, chat)

        self.assertEqual([row["correct"] for row in rows], [False, True])
        self.assertEqual(rows[0]["error"], "Ollama báo lỗi 500: model runner crashed")

    def test_error_with_hint_stops_the_run(self):
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")
        chat = RecordingChat(["CHAT", failure, "SEARCH"])
        questions = [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp"),
            RoutingQuestion(question="có", label="SEARCH", group="dễ nhầm"),
        ]

        with self.assertRaises(OllamaError) as caught:
            measure_all(questions, chat)

        self.assertEqual(caught.exception.hint, "ollama serve")
        self.assertEqual(len(chat.sent), 2)


class ReportTest(unittest.TestCase):
    def test_group_lines_count_correct_answers_per_group_in_first_seen_order(self):
        rows = [
            row("xã giao", "hi", "CHAT", "CHAT"),
            row("nối tiếp", "ai duyệt?", "SEARCH", "SEARCH"),
            row("xã giao", "ok", "CHAT", "SEARCH"),
        ]

        lines = group_lines(rows)

        self.assertEqual(lines, [
            "| nhóm | đúng |",
            "|---|---|",
            "| xã giao | 1/2 |",
            "| nối tiếp | 1/1 |",
        ])

    def test_wrong_lines_name_every_wrong_question(self):
        rows = [
            row("xã giao", "hi", "CHAT", "CHAT"),
            row("dễ nhầm", "có", "SEARCH", "CHAT"),
            row("câu lai", "cảm ơn. mức cọc?", "SEARCH", "CHAT"),
        ]

        lines = wrong_lines(rows)

        self.assertEqual(lines, [
            "Câu sai (2):",
            "- [dễ nhầm] có → CHAT (mong đợi SEARCH)",
            "- [câu lai] cảm ơn. mức cọc? → CHAT (mong đợi SEARCH)",
        ])

    def test_report_has_no_wrong_questions_when_all_are_right(self):
        lines = wrong_lines([row("xã giao", "hi", "CHAT", "CHAT")])

        self.assertEqual(lines, ["Không có câu sai."])

    def test_report_lines_include_groups_total_median_and_wrong_questions(self):
        rows = [
            row("xã giao", "hi", "CHAT", "CHAT"),
            row("xã giao", "ok", "CHAT", "SEARCH"),
        ]
        rows[0]["seconds"] = 0.5
        rows[1]["seconds"] = 1.5

        lines = report_lines(rows)

        self.assertIn("| xã giao | 1/2 |", lines)
        self.assertIn("Tổng: 1/2 câu đúng", lines)
        self.assertIn("Trung vị mỗi lần gọi: 1.00 s", lines)
        self.assertIn("- [xã giao] ok → SEARCH (mong đợi CHAT)", lines)

    def test_run_prints_the_report(self):
        chat = RecordingChat(["CHAT", "SEARCH"])
        questions = [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="có", label="SEARCH", group="dễ nhầm"),
        ]

        rows, output = quietly(run, questions, chat)

        self.assertEqual(len(rows), 2)
        self.assertIn("| xã giao | 1/1 |", output)
        self.assertIn("| dễ nhầm | 1/1 |", output)
        self.assertIn("Tổng: 2/2 câu đúng", output)
        self.assertIn("Không có câu sai.", output)


if __name__ == "__main__":
    unittest.main()
