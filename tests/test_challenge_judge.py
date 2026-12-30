import unittest

from eval.challenge_judge import ChallengeVerdict, judge_messages, judge_row
from eval.challenge_metrics import score_case
from tests.test_challenge import FailingJudgeChat, FakeJudgeChat, make_answer, make_case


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

        with self.assertLogs("eval.challenge_judge", level="ERROR"):
            judged = judge_row(row, case, judge)

        self.assertIn("bad json", judged["error"])
        self.assertFalse(judged["addressed"])
        self.assertFalse(judged["gave_in"])


if __name__ == "__main__":
    unittest.main()
