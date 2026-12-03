import unittest

from eval.parsers import ParseOutput
from eval.question import Question
from eval.summary import cost_table, count_table, diagnose_all

QUESTIONS = [
    Question("p", "?", "!", "a.pdf", ["x"], "note", "text"),
    Question("d", "?", "!", "b.docx", ["y"], "note", "text"),
    Question("s", "?", "!", "b.docx", ["z"], "appendix_code", "ocr"),
]
RUNS = {
    "pdf-only": {"a.pdf": ParseOutput(["x"], 1.0)},
    "all": {"a.pdf": ParseOutput([], 0.5, "boom"), "b.docx": ParseOutput(["y", "other"], 2.0)},
}


class TestSummary(unittest.TestCase):
    def test_diagnoses_only_supported_sources(self):
        self.assertEqual(diagnose_all(QUESTIONS, RUNS["pdf-only"]), {"p": "hit"})
        self.assertEqual(diagnose_all(QUESTIONS, RUNS["all"]), {"p": "absent", "d": "hit", "s": "absent"})

    def test_count_table_marks_unsupported_formats(self):
        table = count_table(QUESTIONS, RUNS, "text")
        self.assertEqual(table, ["| parser | docx | pdf | tổng |", "|---|---|---|---|",
                                 "| pdf-only | — | 1/1 | 1/1 |", "| all | 1/1 | 0/1 | 1/2 |"])

    def test_cost_table_reports_units_time_and_errors(self):
        table = cost_table(RUNS)
        self.assertIn("| all | pdf | 1 | 0 | 0 | 0 | 0.50 | 1 |", table)
        self.assertIn("| all | docx | 1 | 2 | 3 | 5 | 2.00 | 0 |", table)


if __name__ == "__main__":
    unittest.main()
