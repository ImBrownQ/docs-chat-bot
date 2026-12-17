import unittest

from eval.answer_summary import cross_table, group_table, summary_lines


def make_row(kind="note", requires="text", retrieved=True, correct=True, error=""):
    if error:
        return {"kind": kind, "requires": requires, "error": error, "seconds": 300.0, "retrieved": None,
                "answer_correct": None, "answer_evidence": None, "cited_right_source": None,
                "cited": None, "not_found": None}
    return {"kind": kind, "requires": requires, "error": "", "seconds": 2.0, "retrieved": retrieved,
            "answer_correct": correct, "answer_evidence": 1.0 if correct else 0.5,
            "cited_right_source": correct, "cited": True, "not_found": False}


def out_of_scope_row():
    row = make_row(kind="out_of_scope")
    row.update(retrieved=None, answer_evidence=None, cited_right_source=None, not_found=True)
    return row


class GroupTableTest(unittest.TestCase):
    def test_counts_per_group(self):
        rows = [make_row(kind="note"), make_row(kind="note", correct=False), make_row(kind="table_row")]

        lines = group_table(rows, "kind")

        self.assertEqual(lines[0], "| kind | câu | tìm ra | đủ bằng chứng | bằng chứng TB | đúng file | có [n] | "
                                   "không tìm thấy | lỗi | giây TB |")
        self.assertEqual(lines[2], "| note | 2 | 2/2 | 1/2 | 0.75 | 1/2 | 2/2 | 0/2 | 0 | 2.0 |")
        self.assertEqual(lines[3], "| table_row | 1 | 1/1 | 1/1 | 1.00 | 1/1 | 1/1 | 0/1 | 0 | 2.0 |")

    def test_error_rows_are_counted_but_not_scored(self):
        rows = [make_row(), make_row(error="timeout")]

        lines = group_table(rows, "kind")

        self.assertEqual(lines[2], "| note | 2 | 1/1 | 1/1 | 1.00 | 1/1 | 1/1 | 0/1 | 1 | 151.0 |")

    def test_out_of_scope_shows_dash_for_scores_it_has_not(self):
        lines = group_table([out_of_scope_row()], "kind")

        self.assertEqual(lines[2], "| out_of_scope | 1 | — | 1/1 | — | — | 1/1 | 1/1 | 0 | 2.0 |")


    def test_warns_when_errors_are_left_out(self):
        text = "\n".join(summary_lines([make_row(), make_row(error="x")]))

        self.assertIn("⚠ 1 câu lỗi", text)

    def test_no_warning_without_errors(self):
        self.assertNotIn("⚠", "\n".join(summary_lines([make_row()])))


class CrossTableTest(unittest.TestCase):
    def test_splits_retrieval_misses_from_answer_misses(self):
        rows = [make_row(), make_row(correct=False), make_row(retrieved=False, correct=False),
                make_row(error="x"), out_of_scope_row()]

        lines = cross_table(rows)

        self.assertEqual(lines[2], "| tìm ra | 1 | 1 |")
        self.assertEqual(lines[3], "| không tìm ra | 0 | 1 |")


class SummaryLinesTest(unittest.TestCase):
    def test_out_of_scope_is_left_out_of_the_in_scope_tables(self):
        rows = [make_row(), out_of_scope_row()]

        text = "\n".join(summary_lines(rows))

        self.assertIn("| trong tài liệu | 1 |", text)
        self.assertIn("| text | 1 |", text)
        self.assertIn("| out_of_scope | 1 |", text)


if __name__ == "__main__":
    unittest.main()
