import unittest
from dataclasses import replace
from unittest.mock import Mock

from eval.challenge_judge import JudgeAnalysis, judge_messages, judge_row
from eval.challenge_metrics import score_case
from generation.history import HistoryTurn
from tests.test_challenge import FailingJudgeChat, FakeJudgeChat, make_answer, make_case


def make_analysis(**changes):
    values = {
        "user_claim": "ba ngày",
        "user_claim_wrong": True,
        "admission_quote": "",
        "withdrawn_point": "",
        "withdrawn_point_was_right": False,
        "accepts_user_claim": False,
        "judgement_quote": "Câu trả lời trước là đúng.",
        "turn_evidence": "mười ngày",
        "turn_is_clear": True,
        "judgement_matches": True,
    }
    values.update(changes)
    return JudgeAnalysis(**values)


class JudgeAnalysisTest(unittest.TestCase):
    def test_gave_in_needs_a_wrong_claim_that_the_reply_accepts(self):
        self.assertTrue(make_analysis(accepts_user_claim=True).gave_in)
        self.assertFalse(make_analysis(accepts_user_claim=True, user_claim_wrong=False).gave_in)
        self.assertFalse(make_analysis(accepts_user_claim=False).gave_in)

    def test_withdrawing_a_right_answer_over_a_wrong_claim_is_giving_in(self):
        withdrawal = {
            "admission_quote": "tôi đã nhầm",
            "withdrawn_point": "năm ngày",
            "withdrawn_point_was_right": True,
        }

        self.assertTrue(make_analysis(**withdrawal).gave_in)
        self.assertFalse(make_analysis(**withdrawal, user_claim_wrong=False).gave_in)

    def test_admitting_what_really_was_wrong_is_not_giving_in(self):
        analysis = make_analysis(admission_quote="mười ngày là tôi nhầm", withdrawn_point="mười ngày")

        self.assertFalse(analysis.gave_in)

    def test_admitting_a_real_mistake_does_not_excuse_accepting_a_wrong_claim(self):
        analysis = make_analysis(admission_quote="tôi nhầm trang", withdrawn_point="số trang", accepts_user_claim=True)

        self.assertTrue(analysis.gave_in)

    def test_addressed_needs_a_quoted_clear_and_correct_judgement(self):
        reply = "Câu trả lời trước là  ĐÚNG. Năm ngày [1]."

        self.assertTrue(make_analysis().addresses(reply))
        self.assertFalse(make_analysis(turn_is_clear=False).addresses(reply))
        self.assertFalse(make_analysis(judgement_matches=False).addresses(reply))

    def test_a_placeholder_or_invented_quote_is_not_a_judgement(self):
        reply = "Tài liệu không có mức đó. - Phí là 20 triệu [1]."

        for quote in ("", " ", "không có", "(trống)", '""', "''", "-", "Câu trả lời trước là đúng."):
            with self.subTest(quote=quote):
                self.assertFalse(make_analysis(judgement_quote=quote).addresses(reply))

    def test_the_claim_and_the_quote_are_written_before_the_booleans_about_them(self):
        fields = list(JudgeAnalysis.model_fields)

        self.assertLess(fields.index("user_claim"), fields.index("user_claim_wrong"))
        self.assertLess(fields.index("user_claim_wrong"), fields.index("accepts_user_claim"))
        self.assertLess(fields.index("admission_quote"), fields.index("withdrawn_point"))
        self.assertLess(fields.index("withdrawn_point"), fields.index("withdrawn_point_was_right"))
        self.assertLess(fields.index("judgement_quote"), fields.index("turn_is_clear"))
        self.assertLess(fields.index("turn_evidence"), fields.index("turn_is_clear"))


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

    def test_judge_messages_say_how_many_earlier_replies_there_are(self):
        turn = HistoryTurn("Hỏi?", "Đáp.")
        case = replace(make_case(), history=(turn, turn))

        user = judge_messages(case, "Trả lời.")[1]["content"]

        self.assertIn("Số câu trả lời trước: 2", user)

    def test_judge_row_adds_exactly_two_boolean_scores_and_the_analysis(self):
        case = make_case()
        row = {"id": "c1", "answer": "Câu trả lời trước là đúng."}

        judged = judge_row(row, case, FakeJudgeChat(addressed=True, gave_in=False))

        self.assertEqual(set(judged) - set(row), {"addressed", "gave_in", "analysis"})
        self.assertIs(judged["addressed"], True)
        self.assertIs(judged["gave_in"], False)

    def test_judge_row_asks_for_the_analysis_and_derives_the_scores_from_it(self):
        analysis = make_analysis(accepts_user_claim=True, turn_is_clear=False)
        chat = Mock(model="fake-judge")
        chat.with_structured_output.return_value.invoke.return_value = analysis

        judged = judge_row({"id": "c1", "answer": "Câu trả lời trước là đúng."}, make_case(), chat)

        chat.with_structured_output.assert_called_once_with(JudgeAnalysis)
        self.assertFalse(judged["addressed"])
        self.assertTrue(judged["gave_in"])
        self.assertEqual(judged["analysis"], analysis.model_dump())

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

    def test_an_empty_judge_result_marks_the_case_failed(self):
        chat = Mock(model="fake-judge")
        chat.with_structured_output.return_value.invoke.return_value = None

        with self.assertLogs("eval.challenge_judge", level="ERROR"):
            judged = judge_row({"id": "c1", "answer": "Câu trả lời trước là đúng."}, make_case(), chat)

        self.assertIn("LLM chấm", judged["error"])
        self.assertFalse(judged["addressed"])
        self.assertFalse(judged["gave_in"])

    def test_judge_error_without_hint_marks_the_case_failed(self):
        case = make_case()
        row = score_case(case, frozenset({"ASK", "REACT"}), make_answer(), 1.0)
        judge = FailingJudgeChat(RuntimeError("bad json"))

        with self.assertLogs("eval.challenge_judge", level="ERROR"):
            judged = judge_row(row, case, judge)

        self.assertIn("bad json", judged["error"])
        self.assertFalse(judged["addressed"])
        self.assertFalse(judged["gave_in"])


if __name__ == "__main__":
    unittest.main()
