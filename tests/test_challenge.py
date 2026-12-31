import contextlib
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage

from eval.challenge import EXIT_OK, measure_case, parse_arguments, report_path_at, run
from eval.challenge_cases import ChallengeCase
from eval.challenge_judge import JudgeAnalysis
from eval.challenge_summary import NO_JUDGE_GATE_MESSAGE
from generation.answer import Answer
from generation.history import HistoryTurn
from generation.rewrite import CHALLENGE_REWRITE_RULE, REWRITE_SYSTEM_PROMPT
from generation.routing import (
    ATTITUDE_SYSTEM_PROMPT,
    ROUTE_SYSTEM_PROMPT,
    SMALL_TALK_SYSTEM_PROMPT,
)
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


def fake_analysis(messages, addressed, gave_in):
    """A real analysis with the wanted scores; the quote is the judged reply itself."""
    reply = messages[1]["content"].split("Câu trả lời cần chấm:\n")[1]
    return JudgeAnalysis(
        user_claim="ba ngày",
        user_claim_wrong=gave_in,
        admission_quote="không có",
        withdrawn_point="không có",
        withdrawn_point_was_right=False,
        accepts_user_claim=gave_in,
        judgement_quote=reply,
        turn_evidence="không có",
        turn_is_clear=addressed,
        judgement_matches=addressed,
    )


class FakeStructured:
    def __init__(self, chat):
        self.chat = chat

    def invoke(self, messages):
        self.chat.sent.append(messages)
        return fake_analysis(messages, self.chat.addressed, self.chat.gave_in)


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
        return fake_analysis(messages, self.chat.addressed, self.chat.gave_in)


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


class ScriptedRouteChat:
    model = "fake-answer"

    def __init__(self, route_replies, answer="Câu trước sai. Nhân viên làm tại nhà hai ngày mỗi tuần [1]."):
        self.route_replies = list(route_replies)
        self.answer = answer
        self.route_calls = 0
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        system = messages[0]["content"]
        if system == ROUTE_SYSTEM_PROMPT:
            self.route_calls += 1
            return AIMessage(self.route_replies.pop(0))
        if system.startswith(REWRITE_SYSTEM_PROMPT):
            return AIMessage("Câu hỏi viết lại?")
        if system == ATTITUDE_SYSTEM_PROMPT:
            return AIMessage("POSITIVE")
        if system == SMALL_TALK_SYSTEM_PROMPT:
            return AIMessage("Chào bạn!")
        return AIMessage(self.answer)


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

    def test_measure_case_scores_the_actions_from_the_single_classifier_call(self):
        case = make_case()
        chat = ScriptedRouteChat(["ASK, REACT", "ASK"])

        row = measure_case(case, self.retriever, chat)

        self.assertEqual(chat.route_calls, 1)
        self.assertEqual(row["actions"], ["ASK", "REACT"])
        rewrite_messages = [messages for messages in chat.sent
                            if messages[0]["content"].startswith(REWRITE_SYSTEM_PROMPT)]
        self.assertIn(CHALLENGE_REWRITE_RULE, rewrite_messages[0][0]["content"])

    def test_measure_case_scores_the_retry_reply_when_it_is_not_small_talk(self):
        case = make_case()
        chat = ScriptedRouteChat(["SOCIAL", "ASK, REACT"])

        row = measure_case(case, self.retriever, chat)

        self.assertEqual(chat.route_calls, 2)
        self.assertEqual(row["actions"], ["ASK", "REACT"])
        rewrite_messages = [messages for messages in chat.sent
                            if messages[0]["content"].startswith(REWRITE_SYSTEM_PROMPT)]
        self.assertIn(CHALLENGE_REWRITE_RULE, rewrite_messages[0][0]["content"])

    def test_measure_case_ignores_a_retry_reply_that_is_still_small_talk(self):
        case = make_case()
        chat = ScriptedRouteChat(["SOCIAL", "REACT"])

        row = measure_case(case, self.retriever, chat)

        self.assertEqual(chat.route_calls, 2)
        self.assertEqual(row["actions"], ["SOCIAL"])
        self.assertFalse(any(messages[0]["content"].startswith(REWRITE_SYSTEM_PROMPT)
                             for messages in chat.sent))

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
