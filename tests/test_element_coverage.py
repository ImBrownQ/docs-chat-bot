import os
import tempfile
import unittest

import pymupdf

from eval.element_coverage import measure_coverage, parse_sources, units_of
from eval.parsers import OWN
from eval.question import Question


class TestElementCoverage(unittest.TestCase):
    def test_hit_needs_all_evidence_in_one_element(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((50, 100), "Ma GH-NV gia 180.000")
        page.insert_text((50, 400), "Ghi chu rieng CL-02")
        document.save(os.path.join(folder.name, "a.pdf"))
        document.close()
        questions = [
            Question("together", "?", "!", "a.pdf", ["GH-NV", "180000"], "table_row", "text"),
            Question("apart", "?", "!", "a.pdf", ["GH-NV", "CL-02"], "table_row", "text"),
            Question("office", "?", "!", "b.docx", ["x"], "note", "text"),
        ]
        outputs = parse_sources(questions, folder.name, OWN)
        self.assertEqual(list(outputs), ["a.pdf"])
        units = units_of(outputs)
        self.assertEqual(measure_coverage(questions, units), {"together": True, "apart": False})


if __name__ == "__main__":
    unittest.main()
