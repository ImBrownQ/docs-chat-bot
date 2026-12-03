import unittest

from eval.element_coverage import measure_coverage, parse_sources, units_of
from eval.parsers import Parser, ParseOutput
from eval.question import Question

UNITS = ["Ma GH-NV gia 180.000", "Ghi chu rieng CL-02"]


def two_units(paths):
    return {path: ParseOutput(UNITS, 0.0) for path in paths}


class TestElementCoverage(unittest.TestCase):
    def test_hit_needs_all_evidence_in_one_element(self):
        questions = [
            Question("together", "?", "!", "a.pdf", ["GH-NV", "180000"], "table_row", "text"),
            Question("apart", "?", "!", "a.pdf", ["GH-NV", "CL-02"], "table_row", "text"),
            Question("office", "?", "!", "b.docx", ["x"], "note", "text"),
        ]
        outputs = parse_sources(questions, "data", Parser("two-units", (".pdf",), two_units))
        self.assertEqual(list(outputs), ["a.pdf"])
        units = units_of(outputs)
        self.assertEqual(measure_coverage(questions, units), {"together": True, "apart": False})


if __name__ == "__main__":
    unittest.main()
