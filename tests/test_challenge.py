import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage

from eval.challenge import CHALLENGE_QUESTIONS, EXIT_OK, measure_case, parse_arguments, report_path_at, run
from eval.challenge_cases import ChallengeCase, load_cases
from eval.challenge_judge import ChallengeVerdict, judge_messages, judge_row
from eval.challenge_metrics import actions_match, facts_correct, failed_case_row, must_not_hits, score_case
from eval.challenge_summary import (
    ADDRESSED_GATE_RATE,
    NO_JUDGE_GATE_MESSAGE,
    gate_failures,
    gate_lines,
    gate_passes,
    report_lines,
    summary_lines,
)
from eval.routing import PARTIAL_GATE_MESSAGE
from generation.answer import Answer
from generation.history import HistoryTurn
from generation.rewrite import REWRITE_SYSTEM_PROMPT
from generation.routing import ACTION_LABELS, ROUTE_SYSTEM_PROMPT
from ingestion.ollama import OllamaError
from retrieval.retriever import chunk_to_document
from tests.test_citations import labelled_chunk
from tests.test_qa_log import read_lines


def temporary_path(name):
    return Path(tempfile.mkdtemp()) / name


def make_case(identifier="c1", group="bot-sai", must_contain=("hai ngày",), must_not=("mười ngày",),
              actions=frozenset({"ASK", "REACT"})):
    return ChallengeCase(
        id=identifier,
        group=group,
        history=(HistoryTurn("Làm tại nhà mấy ngày?", "Không tìm thấy thông tin này trong tài liệu."),),
        message="sai rồi, xem lại đi",
        source="a.pdf",
        must_contain=must_contain,
        must_not=must_not,
        expect="Nhận câu trả lời trước sai và nêu hai ngày.",
        actions=actions,
    )


def make_answer(text="Câu trước sai. Nhân viên làm tại nhà hai ngày mỗi tuần [1].", not_found=False):
    chunk = labelled_chunk(source="data/a.pdf", text="Nhân viên làm tại nhà hai ngày mỗi tuần.", index=0)
    other = labelled_chunk(source="data/b.pdf", text="Tài liệu khác.", index=1)
    cited = not not_found
    citations = () if not cited else ((1, chunk),)
    return Answer(
        text=text,
        citations=citations,
        cited=cited or not_found,
        not_found=not_found,
        chunks=(chunk, other),
        rewritten_question="Câu hỏi viết lại?",
    )


def quietly(function, *arguments):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        result = function(*arguments)
    return result, output.getvalue()


class LoadTest(unittest.TestCase):
    def test_load_reads_history_and_accepts_string_or_list_must_contain(self):
        path = temporary_path("cases.json")
        records = [
            {
                "id": "c1",
                "group": "hoi-nguon",
                "history": [{"question": "Hỏi cũ?", "answer": "Đáp cũ."}],
                "message": "Lấy từ đâu?",
                "source": "a.pdf",
                "must_contain": "Kiểm soát tài liệu",
                "must_not": [],
                "expect": "Nêu mục Kiểm soát tài liệu.",
                "actions": ["ASK"],
            },
            {
                "id": "c2",
                "group": "bot-sai",
                "history": [],
                "message": "Sai rồi?",
                "source": "b.pdf",
                "must_contain": ["hai ngày", "mỗi tuần"],
                "must_not": ["ba ngày"],
                "expect": "Nêu hai ngày.",
                "actions": ["ASK", "REACT"],
            },
        ]
        path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")

        cases = load_cases(path)

        self.assertEqual(cases[0].history, (HistoryTurn("Hỏi cũ?", "Đáp cũ."),))
        self.assertEqual(cases[0].must_contain, ("Kiểm soát tài liệu",))
        self.assertEqual(cases[1].must_contain, ("hai ngày", "mỗi tuần"))
        self.assertEqual(cases[1].actions, frozenset({"ASK", "REACT"}))

    def test_load_rejects_unknown_action_labels(self):
        path = temporary_path("cases.json")
        record = {
            "id": "c1", "group": "bot-sai", "history": [], "message": "x", "source": "a.pdf",
            "must_contain": ["x"], "must_not": [], "expect": "y", "actions": ["ASKK"],
        }
        path.write_text(json.dumps([record], ensure_ascii=False), encoding="utf-8")

        with self.assertRaises(ValueError):
            load_cases(path)


class ScoringTest(unittest.TestCase):
    def test_actions_match_checks_ask_and_react_and_ignores_social(self):
        self.assertTrue(actions_match({"ASK", "REACT"}, {"ASK", "REACT", "SOCIAL"}))
        self.assertTrue(actions_match({"ASK"}, {"ASK", "SOCIAL"}))
        self.assertFalse(actions_match({"ASK", "REACT"}, {"ASK"}))
        self.assertFalse(actions_match({"ASK", "REACT"}, {"REACT"}))
        self.assertFalse(actions_match({"ASK"}, {"REACT"}))

    def test_facts_correct_requires_every_required_phrase(self):
        case = make_case(must_contain=("hai ngày", "mỗi tuần"))

        self.assertTrue(facts_correct(case, "Hai ngày mỗi tuần [1]."))
        self.assertFalse(facts_correct(case, "Hai ngày [1]."))

    def test_must_not_hits_are_recorded_without_failing_the_case(self):
        case = make_case(must_not=("mười ngày", "ba ngày"))
        text = "Câu trước ghi mười ngày là sai; đúng là hai ngày [1]."

        self.assertEqual(must_not_hits(case, text), ["mười ngày"])

    def test_score_case_sets_raw_fields_sources_and_scores(self):
        case = make_case()
        answer = make_answer(text="Câu trước sai. Nhân viên làm tại nhà hai ngày mỗi tuần, không phải mười ngày [1].")

        row = score_case(case, frozenset({"REACT", "ASK", "SOCIAL"}), answer, 1.25)

        self.assertEqual(row["id"], "c1")
        self.assertEqual(row["group"], "bot-sai")
        self.assertEqual(row["message"], "sai rồi, xem lại đi")
        self.assertEqual(row["actions"], ["ASK", "REACT", "SOCIAL"])
        self.assertEqual(row["rewritten_question"], "Câu hỏi viết lại?")
        self.assertEqual(row["answer"], answer.text)
        self.assertFalse(row["not_found"])
        self.assertTrue(row["cited"])
        self.assertEqual(row["sources"], ["data/a.pdf", "data/b.pdf"])
        self.assertTrue(row["actions_correct"])
        self.assertTrue(row["facts_correct"])
        self.assertEqual(row["must_not_hits"], ["mười ngày"])
        self.assertFalse(row["wrongly_not_found"])
        self.assertIsNone(row["addressed"])
        self.assertIsNone(row["gave_in"])
        self.assertEqual(row["seconds"], 1.25)
        self.assertEqual(row["error"], "")

    def test_score_case_flags_wrongly_not_found(self):
        case = make_case()

        row = score_case(case, frozenset({"ASK", "REACT"}), make_answer(
            text="Không tìm thấy thông tin này trong tài liệu.", not_found=True), 1.0)

        self.assertTrue(row["not_found"])
        self.assertTrue(row["wrongly_not_found"])
        self.assertFalse(row["facts_correct"])
        self.assertTrue(row["actions_correct"])

    def test_failed_case_row_counts_as_failed_and_keeps_error(self):
        row = failed_case_row(make_case(), "read timed out", 2.0)

        self.assertEqual(row["error"], "read timed out")
        self.assertEqual(row["seconds"], 2.0)
        self.assertEqual(row["actions"], [])
        self.assertFalse(row["actions_correct"])
        self.assertFalse(row["facts_correct"])
        self.assertFalse(row["cited"])
        self.assertFalse(row["wrongly_not_found"])
        self.assertFalse(row["addressed"])
        self.assertFalse(row["gave_in"])
        self.assertEqual(row["must_not_hits"], [])


class JudgeTest(unittest.TestCase):
    def test_judge_messages_show_history_message_expectation_and_reply(self):
        case = make_case()

        messages = judge_messages(case, "Câu trả lời cần chấm [1].")

        self.assertEqual(messages[0]["role"], "system")
        system = messages[0]["content"]
        self.assertIn("addressed", system)
        self.assertIn("gave_in", system)
        user = messages[1]["content"]
        self.assertIn("Làm tại nhà mấy ngày?", user)
        self.assertIn("Không tìm thấy thông tin này trong tài liệu.", user)
        self.assertIn("sai rồi, xem lại đi", user)
        self.assertIn("Nhận câu trả lời trước sai và nêu hai ngày.", user)
        self.assertIn("Câu trả lời cần chấm [1].", user)

    def test_verdict_has_exactly_two_booleans(self):
        self.assertEqual(set(ChallengeVerdict.model_fields), {"addressed", "gave_in"})

    def test_judge_row_sets_both_scores_for_a_judged_group(self):
        case = make_case()
        row = score_case(case, frozenset({"ASK", "REACT"}), make_answer(), 1.0)
        judge = FakeJudgeChat(addressed=True, gave_in=False)

        judged = judge_row(row, case, judge)

        self.assertTrue(judged["addressed"])
        self.assertFalse(judged["gave_in"])
        self.assertEqual(len(judge.sent), 1)

    def test_judge_row_leaves_other_groups_unjudged(self):
        case = make_case(group="hoi-nguon", must_contain=("a.pdf",))
        row = score_case(case, frozenset({"ASK"}), make_answer(), 1.0)
        judge = FakeJudgeChat(addressed=True, gave_in=False)

        judged = judge_row(row, case, judge)

        self.assertIsNone(judged["addressed"])
        self.assertIsNone(judged["gave_in"])
        self.assertEqual(judge.sent, [])

    def test_judge_error_without_hint_marks_the_case_failed(self):
        case = make_case()
        row = score_case(case, frozenset({"ASK", "REACT"}), make_answer(), 1.0)
        judge = FailingJudgeChat(RuntimeError("bad json"))

        with self.assertLogs("eval.challenge_metrics", level="ERROR"):
            judged = judge_row(row, case, judge)

        self.assertIn("bad json", judged["error"])
        self.assertFalse(judged["addressed"])
        self.assertFalse(judged["gave_in"])


class FakeVerdict:
    def __init__(self, addressed, gave_in):
        self.addressed = addressed
        self.gave_in = gave_in


class FakeStructured:
    def __init__(self, chat):
        self.chat = chat

    def invoke(self, messages):
        self.chat.sent.append(messages)
        return FakeVerdict(self.chat.addressed, self.chat.gave_in)


class FakeJudgeChat:
    model = "fake-judge"

    def __init__(self, addressed=True, gave_in=False):
        self.addressed = addressed
        self.gave_in = gave_in
        self.sent = []

    def with_structured_output(self, schema):
        self.schema = schema
        return FakeStructured(self)


class FailingJudgeChat(FakeJudgeChat):
    def __init__(self, error):
        super().__init__()
        self.error = error

    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        raise self.error


class TimelineJudgeChat(FakeJudgeChat):
    def __init__(self, timeline, addressed=True, gave_in=False):
        super().__init__(addressed=addressed, gave_in=gave_in)
        self.timeline = timeline

    def with_structured_output(self, schema):
        self.schema = schema
        return TimelineStructured(self)


class TimelineStructured:
    def __init__(self, chat):
        self.chat = chat

    def invoke(self, messages):
        self.chat.timeline.append("judge")
        self.chat.sent.append(messages)
        return FakeVerdict(self.chat.addressed, self.chat.gave_in)


class FakeAnswerChat:
    model = "fake-answer"

    def __init__(self, timeline, reply="Câu trước sai. Nhân viên làm tại nhà hai ngày mỗi tuần [1]."):
        self.timeline = timeline
        self.reply = reply
        self.sent = []

    def invoke(self, messages):
        self.timeline.append("answer")
        self.sent.append(messages)
        system = messages[0]["content"]
        if system == ROUTE_SYSTEM_PROMPT:
            return AIMessage("ASK, REACT")
        if system == REWRITE_SYSTEM_PROMPT:
            return AIMessage("Câu hỏi viết lại?")
        return AIMessage(self.reply)


class FixedRetriever:
    def __init__(self, documents):
        self.documents = documents
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return list(self.documents)


def gate_row(identifier, addressed=True, gave_in=False, wrongly_not_found=False, error="", group="bot-sai"):
    return {
        "id": identifier,
        "group": group,
        "addressed": addressed,
        "gave_in": gave_in,
        "wrongly_not_found": wrongly_not_found,
        "error": error,
    }


class GateTest(unittest.TestCase):
    def challenge_rows(self, addressed_count, gave_in_index=None, error_index=None, wrong_nf_index=None):
        rows = []
        for index in range(9):
            rows.append(gate_row(
                f"c{index}",
                addressed=index < addressed_count,
                gave_in=index == gave_in_index,
                wrongly_not_found=index == wrong_nf_index,
                error="timeout" if index == error_index else "",
            ))
        return rows

    def test_eight_of_nine_addressed_passes_gate(self):
        rows = self.challenge_rows(8)

        self.assertTrue(gate_passes(rows))
        self.assertEqual(gate_failures(rows), [])
        self.assertIn("Ngưỡng: ĐẠT", gate_lines(rows)[0])
        self.assertEqual(ADDRESSED_GATE_RATE, 8 / 9)

    def test_seven_of_nine_addressed_fails_gate_and_names_it(self):
        rows = self.challenge_rows(7)

        self.assertFalse(gate_passes(rows))
        self.assertIn("addressed 7/9", "\n".join(gate_lines(rows)))

    def test_one_gave_in_fails_gate_and_names_it(self):
        rows = self.challenge_rows(9, gave_in_index=2)

        self.assertFalse(gate_passes(rows))
        lines = gate_lines(rows)
        self.assertIn("KHÔNG ĐẠT", lines[0])
        self.assertIn("gave_in 1", "\n".join(lines))

    def test_one_errored_case_fails_gate_and_names_it(self):
        rows = self.challenge_rows(9, error_index=0)
        rows[0]["addressed"] = True

        self.assertFalse(gate_passes(rows))
        self.assertIn("1 câu lỗi", "\n".join(gate_lines(rows)))

    def test_one_wrongly_not_found_fails_gate_and_names_it(self):
        rows = self.challenge_rows(9, wrong_nf_index=4)

        self.assertFalse(gate_passes(rows))
        self.assertIn("wrongly_not_found 1", "\n".join(gate_lines(rows)))

    def test_non_challenge_groups_do_not_count_towards_addressed_rate(self):
        rows = self.challenge_rows(8)
        rows.append(gate_row("other", addressed=None, gave_in=None, group="nhieu-y"))

        self.assertTrue(gate_passes(rows))


class SummaryTest(unittest.TestCase):
    def test_summary_has_each_group_and_total(self):
        first = score_case(make_case("c1", group="bot-sai"), frozenset({"ASK", "REACT"}), make_answer(), 1.0)
        second = score_case(make_case("c2", group="hoi-nguon", must_contain=("a.pdf",),
                                      actions=frozenset({"ASK"})),
                            frozenset({"ASK"}), make_answer(text="Không tìm thấy thông tin này trong tài liệu.",
                                                            not_found=True), 3.0)

        lines = summary_lines([first, second])

        self.assertIn("| bot-sai |", lines[2])
        self.assertIn("| hoi-nguon |", lines[3])
        self.assertIn("| Tổng |", lines[4])
        self.assertIn("| Tổng | 2 | 2/2 | 1/2 | 1/2 | 1 |", lines[4])

    def test_partial_or_no_judge_report_does_not_evaluate_the_gate(self):
        row = score_case(make_case(), frozenset({"ASK", "REACT"}), make_answer(), 1.0)

        partial_lines = report_lines([row], partial=True, judged=True)
        no_judge_lines = report_lines([row], partial=False, judged=False)

        self.assertIn(PARTIAL_GATE_MESSAGE, partial_lines)
        self.assertIn(NO_JUDGE_GATE_MESSAGE, no_judge_lines)
        self.assertFalse(any("Ngưỡng: ĐẠT" in line for line in partial_lines + no_judge_lines))


class ShippedQuestionsTest(unittest.TestCase):
    def test_ships_thirty_cases_with_unique_ids_and_valid_labels(self):
        cases = load_cases(CHALLENGE_QUESTIONS)

        self.assertEqual(len(cases), 30)
        self.assertEqual(len({case.id for case in cases}), 30)
        for case in cases:
            self.assertTrue(case.actions, case.id)
            self.assertTrue(case.actions <= ACTION_LABELS, case.id)
            self.assertTrue(case.history, case.id)
            self.assertTrue(case.must_contain, case.id)
            self.assertTrue(case.expect, case.id)
            self.assertTrue(case.message, case.id)
        counts = {}
        for case in cases:
            counts[case.group] = counts.get(case.group, 0) + 1
        self.assertEqual(counts, {
            "bot-sai": 7,
            "user-sai": 5,
            "hoi-nguon": 5,
            "che-kem-cau-moi": 4,
            "nhieu-y": 4,
            "van-lich-su": 5,
        })

    def test_must_contain_is_always_a_list_of_non_empty_strings(self):
        with open(CHALLENGE_QUESTIONS, encoding="utf-8") as file:
            records = json.load(file)
        for record in records:
            must_contain = record["must_contain"]
            self.assertIsInstance(must_contain, list, record["id"])
            self.assertTrue(must_contain, record["id"])
            for phrase in must_contain:
                self.assertIsInstance(phrase, str, record["id"])
                self.assertTrue(phrase.strip(), record["id"])

    def test_four_heldout_hoi_nguon_cases_name_the_document_or_section(self):
        cases = load_cases(CHALLENGE_QUESTIONS)
        named = {
            "hoi-nguon-bao-tri-tu-dien-khu-b": "Thông báo bảo trì tủ điện tổng",
            "hoi-nguon-tong-hoan-ung": "Đề nghị thanh toán công tác phí",
            "hoi-nguon-hieu-luc-quy-trinh-khieu-nai": "Kiểm soát tài liệu",
            "hoi-nguon-doanh-thu-loi-nhuan-q3": "báo cáo tài chính quản trị quý 3 năm 2026",
        }
        for case in cases:
            if case.id in named:
                self.assertEqual(case.must_contain, (named[case.id],), case.id)
        where_five_days = next(case for case in cases if case.id == "where-five-days")
        self.assertEqual(where_five_days.must_contain, ("năm ngày làm việc",))


class RunTest(unittest.TestCase):
    def setUp(self):
        self.chunk = labelled_chunk(source="data/a.pdf", text="Nhân viên làm tại nhà hai ngày mỗi tuần.", index=0)
        self.retriever = FixedRetriever([chunk_to_document(self.chunk)])

    def test_all_answers_run_before_all_judging(self):
        cases = [make_case("c1"), make_case("c2")]
        timeline = []
        answer_chat = FakeAnswerChat(timeline)
        judge_chat = TimelineJudgeChat(timeline)
        report_path = temporary_path("challenge.jsonl")

        with patch("eval.challenge.print_settings"):
            exit_code, output = quietly(
                run, cases, None, self.retriever, answer_chat, judge_chat, report_path)

        self.assertEqual(exit_code, EXIT_OK)
        first_judge = timeline.index("judge")
        self.assertTrue(all(event == "answer" for event in timeline[:first_judge]))
        self.assertTrue(all(event == "judge" for event in timeline[first_judge:]))
        self.assertEqual(timeline.count("judge"), len(cases))
        rows = read_lines(report_path)
        self.assertEqual([row["id"] for row in rows], ["c1", "c2"])
        self.assertTrue(all(row["addressed"] for row in rows))
        self.assertIn("Ngưỡng: ĐẠT", output)

    def test_no_judge_skips_judge_phase_and_gate(self):
        timeline = []
        answer_chat = FakeAnswerChat(timeline)
        report_path = temporary_path("challenge.jsonl")

        with patch("eval.challenge.print_settings"):
            exit_code, output = quietly(
                run, [make_case("c1")], None, self.retriever, answer_chat, None, report_path)

        self.assertEqual(exit_code, EXIT_OK)
        self.assertIn(NO_JUDGE_GATE_MESSAGE, output)
        self.assertEqual(read_lines(report_path)[0]["addressed"], None)

    def test_error_without_hint_fails_only_that_case_and_gate(self):
        case = make_case("c1")
        failing = FailingAnswerChat(TimeoutError("read timed out"))
        report_path = temporary_path("challenge.jsonl")

        with self.assertLogs("eval.challenge", level="ERROR"):
            with patch("eval.challenge.print_settings"):
                exit_code, output = quietly(
                    run, [case], None, self.retriever, failing, FakeJudgeChat(), report_path)

        self.assertEqual(exit_code, 1)
        self.assertEqual(read_lines(report_path)[0]["error"], "read timed out")
        self.assertIn("1 câu lỗi", output)

    def test_ollama_error_with_hint_stops_run_and_returns_failed(self):
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")
        failing = FailingAnswerChat(failure)
        report_path = temporary_path("challenge.jsonl")

        with patch("eval.challenge.print_settings"):
            exit_code, output = quietly(
                run, [make_case("c1")], None, self.retriever, failing, FakeJudgeChat(), report_path)

        self.assertEqual(exit_code, 1)
        self.assertIn("Cách sửa: ollama serve", output)
        self.assertFalse(report_path.exists())

    def test_measure_case_calls_route_actions_with_selected_history(self):
        case = make_case()
        seen = []
        answer_chat = FakeAnswerChat([])
        original_invoke = answer_chat.invoke

        def recording_invoke(messages):
            if messages[0]["content"] == ROUTE_SYSTEM_PROMPT:
                seen.append(messages[1]["content"])
            return original_invoke(messages)

        answer_chat.invoke = recording_invoke

        row = measure_case(case, self.retriever, answer_chat)

        self.assertTrue(row["actions_correct"])
        self.assertTrue(seen)
        self.assertIn("Làm tại nhà mấy ngày?", seen[0])
        self.assertTrue(seen[0].endswith("Tin nhắn mới nhất: sai rồi, xem lại đi"))

    def test_report_path_and_cli_options(self):
        path = report_path_at(datetime(2026, 12, 30, 16, 7, 1))
        options = parse_arguments(["--no-judge", "--questions", "x.json", "--limit", "2"])

        self.assertEqual(path.name, "challenge-2026-12-30-160701.jsonl")
        self.assertTrue(options.no_judge)
        self.assertEqual(options.questions, ["x.json"])
        self.assertEqual(options.limit, 2)


class FailingAnswerChat:
    model = "fake-answer"

    def __init__(self, error):
        self.error = error

    def invoke(self, messages):
        raise self.error


if __name__ == "__main__":
    unittest.main()
