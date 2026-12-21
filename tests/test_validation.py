import os
import tempfile
import unittest

from eval.question import Question, load_questions, save_questions
from eval.validation import find_unsupported
from tests.tiny_pdf import write_tiny_pdf


def question(identifier, evidence, requires="text"):
    return Question(identifier, "?", "!", "a.pdf", evidence, "summary", requires)


class TestValidation(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        write_tiny_pdf(os.path.join(self.folder.name, "a.pdf"), ["GH-NV 24 180.000"])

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

    def test_file_without_answer_evidence_still_loads(self):
        path = os.path.join(self.folder.name, "old.json")
        with open(path, "w", encoding="utf-8") as file:
            file.write('[{"id": "a", "question": "?", "answer": "!", "source": "a.pdf", '
                       '"evidence": ["x"], "kind": "note", "requires": "text"}]')
        self.assertEqual(load_questions(path)[0].answer_evidence, [])


if __name__ == "__main__":
    unittest.main()
