import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from eval.question import Question, save_questions
from eval.routing import (
    EVAL_GROUP,
    EVAL_PREVIOUS,
    EXIT_FAILED,
    EXIT_OK,
    OUT_OF_SCOPE_GROUP,
    PARTIAL_GATE_MESSAGE,
    ROUTING_QUESTIONS,
    RoutingQuestion,
    gate_lines,
    gate_passes,
    group_lines,
    load_all,
    load_eval_questions,
    load_routing_questions,
    main,
    measure_all,
    median_seconds,
    parse_arguments,
    report_lines,
    run,
    wrong_lines,
)
from generation.history import HistoryTurn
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
    def test_load_routing_questions_reads_question_label_group_and_previous(self):
        path = save_routing_questions([
            {"question": "hi", "label": "CHAT", "group": "xã giao"},
            {"question": "ai duyệt?", "label": "SEARCH", "group": "nối tiếp",
             "previous": {"question": "Hỏi cũ?", "answer": "Đáp cũ."}},
        ])

        questions = load_routing_questions(path)

        self.assertEqual(questions, [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp",
                            previous=HistoryTurn("Hỏi cũ?", "Đáp cũ.")),
        ])

    def test_eval_questions_are_all_expected_to_search_with_a_previous_turn(self):
        path = temporary_path("questions.json")
        save_questions([make_question("q1"), make_question("q2")], path)

        questions = load_eval_questions([path])

        self.assertEqual(questions, [
            RoutingQuestion(question="Câu hỏi q1?", label="SEARCH", group=EVAL_GROUP, previous=EVAL_PREVIOUS),
            RoutingQuestion(question="Câu hỏi q2?", label="SEARCH", group=EVAL_GROUP, previous=EVAL_PREVIOUS),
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
        self.assertEqual(len(questions), 196)
        self.assertEqual(counts, {
            "xã giao": 25, "nối tiếp": 13, "dễ nhầm": 15, "câu lai": 10,
            "thái độ": 31, "thái độ 2": 28, "cần tra": 24, "cần tra 2": 20,
            "chức danh": 14, "về trợ lý": 4, "chức danh 2": 12,
        })
        reactions = {"đúng rồi", "câu trả lời sai rồi", "giúp tôi với", "bạn đọc được file scan không?"}
        for question in questions:
            if question.group in ("xã giao", "thái độ", "thái độ 2", "về trợ lý"):
                expected = "CHAT"
            elif question.group == "dễ nhầm":
                expected = "CHAT" if question.question in reactions else "SEARCH"
            else:
                expected = "SEARCH"
            self.assertEqual(question.label, expected, question.question)
        self.assertNotIn("vcl", [question.question for question in questions])
        self.assertIn("nghỉ ốm", [question.question for question in questions])
        for question in questions:
            if question.group in ("nối tiếp", "dễ nhầm", "thái độ", "thái độ 2", "cần tra", "cần tra 2"):
                self.assertIsNotNone(question.previous, question.question)
        job_titles = [question for question in questions if question.group == "chức danh"]
        self.assertGreaterEqual(len(job_titles), 12)
        self.assertTrue(all("trợ lý" in question.question for question in job_titles))
        self.assertTrue(any(question.previous is None for question in job_titles))
        self.assertTrue(any(question.previous is not None for question in job_titles))
        bot_questions = [question for question in questions if question.group == "về trợ lý"]
        self.assertEqual(len(bot_questions), 4)
        self.assertTrue(all(question.label == "CHAT" for question in bot_questions))
        extra_job_titles = [question for question in questions if question.group == "chức danh 2"]
        self.assertEqual(len(extra_job_titles), 12)
        self.assertTrue(all(question.label == "SEARCH" for question in extra_job_titles))
        self.assertTrue(all(question.previous is None for question in extra_job_titles))
        extra_questions = {question.question for question in extra_job_titles}
        self.assertIn("trợ lý bán hàng là ai?", extra_questions)
        self.assertIn("trợ lý dự án tên là gì?", extra_questions)
        self.assertIn("trợ lý dự án tên gì vậy?", extra_questions)
        self.assertIn("còn trợ lý kho?", extra_questions)
        self.assertIn("trợ lý AI của công ty do ai phụ trách?", extra_questions)
        pairs = []
        for question in questions:
            previous = None
            if question.previous is not None:
                previous = (question.previous.question, question.previous.answer)
            pairs.append((question.question, previous))
        self.assertEqual(len(pairs), len(set(pairs)))

    def test_committed_eval_sets_have_248_questions(self):
        questions = load_eval_questions()

        self.assertEqual(len(questions), 248)
        self.assertTrue(all(question.label == "SEARCH" for question in questions))
        self.assertEqual(sum(1 for question in questions if question.group == EVAL_GROUP), 238)
        self.assertEqual(sum(1 for question in questions if question.group == OUT_OF_SCOPE_GROUP), 10)
        self.assertTrue(all(question.previous == EVAL_PREVIOUS for question in questions))


class MeasureTest(unittest.TestCase):
    def test_measures_each_question_with_the_model_in_order(self):
        chat = RecordingChat(["SOCIAL", "ASK", "REACT, ASK"])
        questions = [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp"),
            RoutingQuestion(question="có", label="CHAT", group="dễ nhầm"),
        ]

        rows = measure_all(questions, chat)

        self.assertEqual([row["predicted"] for row in rows], ["CHAT", "SEARCH", "SEARCH"])
        self.assertEqual([row["correct"] for row in rows], [True, True, False])
        self.assertEqual([messages[1]["content"] for messages in chat.sent],
                         ["Tin nhắn mới nhất: hi", "Tin nhắn mới nhất: ai duyệt?", "Tin nhắn mới nhất: có"])

    def test_previous_turn_is_sent_to_the_classifier(self):
        previous = HistoryTurn("Câu trước?", "Đáp trước.")
        chat = RecordingChat(["ASK"])
        questions = [RoutingQuestion(question="còn gì?", label="SEARCH", group="nối tiếp", previous=previous)]

        rows = measure_all(questions, chat)

        self.assertEqual([row["correct"] for row in rows], [True])
        user = chat.sent[0][1]["content"]
        self.assertIn("Lượt trước", user)
        self.assertIn("Câu trước?", user)
        self.assertIn("Đáp trước.", user)
        self.assertTrue(user.endswith("Tin nhắn mới nhất: còn gì?"))

    def test_median_seconds_is_the_middle_value(self):
        rows = [{"seconds": 1.0}, {"seconds": 3.0}, {"seconds": 2.0}]

        self.assertEqual(median_seconds(rows), 2.0)

    def test_error_without_hint_fails_only_that_question_and_shows_its_error(self):
        chat = RecordingChat(["REACT", TimeoutError("read timed out"), "ASK"])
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
        chat = RecordingChat([failure, "ASK"])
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
        chat = RecordingChat(["REACT", failure, "ASK"])
        questions = [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="ai duyệt?", label="SEARCH", group="nối tiếp"),
            RoutingQuestion(question="có", label="SEARCH", group="dễ nhầm"),
        ]

        with self.assertRaises(OllamaError) as caught:
            measure_all(questions, chat)

        self.assertEqual(caught.exception.hint, "ollama serve")
        self.assertEqual(len(chat.sent), 2)


class GateTest(unittest.TestCase):
    def test_gate_passes_when_all_gated_search_is_right_and_chat_rate_is_at_least_93_percent(self):
        rows = [
            row("eval", "Câu hỏi?", "SEARCH", "SEARCH"),
            row(OUT_OF_SCOPE_GROUP, "Ngoài phạm vi?", "SEARCH", "CHAT"),
        ]
        rows.extend(row("xã giao", f"c{i}", "CHAT", "CHAT") for i in range(14))
        rows.append(row("xã giao", "sai", "CHAT", "SEARCH"))

        self.assertTrue(gate_passes(rows))
        lines = gate_lines(rows)
        self.assertEqual(len(lines), 1)
        self.assertIn("Ngưỡng: ĐẠT", lines[0])
        self.assertIn("SEARCH 1/1", lines[0])
        self.assertIn("CHAT 14/15", lines[0])

    def test_gate_fails_when_a_gated_search_question_is_missed(self):
        rows = [
            row("eval", "Câu hỏi?", "SEARCH", "CHAT"),
            row("xã giao", "hi", "CHAT", "CHAT"),
        ]

        self.assertFalse(gate_passes(rows))
        self.assertIn("Ngưỡng: KHÔNG ĐẠT", gate_lines(rows)[0])

    def test_gate_fails_when_chat_is_below_93_percent(self):
        rows = [row("eval", "Câu hỏi?", "SEARCH", "SEARCH")]
        rows.extend(row("xã giao", f"c{i}", "CHAT", "CHAT") for i in range(13))
        rows.extend(row("xã giao", f"s{i}", "CHAT", "SEARCH") for i in range(2))

        self.assertFalse(gate_passes(rows))
        self.assertIn("CHAT 13/15", gate_lines(rows)[0])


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
        chat = RecordingChat(["SOCIAL", "ASK"])
        questions = [
            RoutingQuestion(question="hi", label="CHAT", group="xã giao"),
            RoutingQuestion(question="có", label="SEARCH", group="dễ nhầm"),
        ]

        rows, output = quietly(run, questions, chat)

        self.assertEqual(len(rows), 2)
        self.assertIn("| xã giao | 1/1 |", output)
        self.assertIn("| dễ nhầm | 1/1 |", output)
        self.assertIn("Tổng: 2/2 câu đúng", output)
        self.assertIn("Ngưỡng: ĐẠT", output)
        self.assertIn("Không có câu sai.", output)


class LimitTest(unittest.TestCase):
    def test_limit_below_one_is_rejected_with_a_clear_argparse_error(self):
        for value in ("0", "-3"):
            with self.subTest(value=value):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as caught:
                        parse_arguments(["--limit", value])
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("--limit", stderr.getvalue())
                self.assertIn("1", stderr.getvalue())

    def test_partial_report_prints_threshold_not_evaluated(self):
        rows = [row("eval", "Câu hỏi?", "SEARCH", "CHAT")]

        lines = report_lines(rows, partial=True)

        self.assertIn(PARTIAL_GATE_MESSAGE, lines)
        self.assertFalse(any(line.startswith("Ngưỡng: ĐẠT") or line.startswith("Ngưỡng: KHÔNG ĐẠT")
                             for line in lines))

    def test_partial_run_exits_zero_even_when_rows_would_fail_the_gate(self):
        questions = [RoutingQuestion(question="có", label="SEARCH", group="eval")]
        chat = RecordingChat(["REACT"])
        output = io.StringIO()

        with patch("eval.routing.load_all", return_value=questions), \
                patch("eval.routing.build_chat", return_value=chat):
            with contextlib.redirect_stdout(output):
                exit_code = main(["--limit", "1"])

        self.assertEqual(exit_code, EXIT_OK)
        self.assertIn(PARTIAL_GATE_MESSAGE, output.getvalue())

    def test_full_run_returns_failed_when_gate_fails(self):
        questions = [RoutingQuestion(question="có", label="SEARCH", group="eval")]
        chat = RecordingChat(["REACT"])
        output = io.StringIO()

        with patch("eval.routing.load_all", return_value=questions), \
                patch("eval.routing.build_chat", return_value=chat):
            with contextlib.redirect_stdout(output):
                exit_code = main([])

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("Ngưỡng: KHÔNG ĐẠT", output.getvalue())

    def test_partial_run_still_fails_on_service_error_with_hint(self):
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")
        questions = [RoutingQuestion(question="có", label="SEARCH", group="eval")]
        chat = RecordingChat([failure])
        output = io.StringIO()

        with patch("eval.routing.load_all", return_value=questions), \
                patch("eval.routing.build_chat", return_value=chat):
            with contextlib.redirect_stdout(output):
                exit_code = main(["--limit", "1"])

        self.assertEqual(exit_code, EXIT_FAILED)
        self.assertIn("Cách sửa: ollama serve", output.getvalue())


if __name__ == "__main__":
    unittest.main()
