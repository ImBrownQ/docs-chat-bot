import unittest

from eval.challenge_metrics import actions_match, facts_correct, failed_case_row, must_not_hits, score_case
from tests.test_challenge import make_answer, make_case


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


if __name__ == "__main__":
    unittest.main()
