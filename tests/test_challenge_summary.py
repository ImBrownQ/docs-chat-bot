import unittest

from eval.challenge_metrics import score_case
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
from tests.test_challenge import make_answer, make_case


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
    def test_group_names_are_shared_from_summary(self):
        from eval.summary import group_names

        rows = [{"group": "b"}, {"group": "a"}, {"group": "b"}]

        self.assertEqual(group_names(rows), ["b", "a"])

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


if __name__ == "__main__":
    unittest.main()
