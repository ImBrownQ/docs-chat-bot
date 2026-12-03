import os
import tempfile
import unittest

import pymupdf

from eval.question import Question, load_questions, save_questions
from eval.validation import find_unsupported


def question(identifier, evidence, requires="text"):
    return Question(identifier, "?", "!", "a.pdf", evidence, "summary", requires)


class TestValidation(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        document = pymupdf.open()
        document.new_page().insert_text((50, 100), "GH-NV 24 180.000")
        document.save(os.path.join(self.folder.name, "a.pdf"))
        document.close()

    def test_reports_only_missing_evidence_of_text_questions(self):
        questions = [question("ok", ["GH-NV", "180000"]), question("bad", ["GH-NV", "999"]),
                     question("scan", ["PL-1"], "ocr")]
        self.assertEqual(find_unsupported(questions, self.folder.name), {"bad": ["999"]})

    def test_empty_evidence_is_unsupported_for_text_questions(self):
        self.assertEqual(find_unsupported([question("none", [])], self.folder.name), {"none": []})

    def test_round_trip(self):
        path = os.path.join(self.folder.name, "q.json")
        questions = [question("ok", ["Điều hành"])]
        save_questions(questions, path)
        self.assertEqual(load_questions(path), questions)


if __name__ == "__main__":
    unittest.main()
