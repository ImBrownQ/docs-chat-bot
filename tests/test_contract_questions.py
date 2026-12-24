import unittest
from pathlib import Path

from eval.question import load_questions
from eval.validation import find_unsupported

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTRACT_QUESTIONS = REPO_ROOT / "eval" / "contract_questions.json"
CONTRACT_DATA = REPO_ROOT / "data" / "hop_dong_thue"


class ContractQuestionsTest(unittest.TestCase):
    def setUp(self):
        self.questions = load_questions(CONTRACT_QUESTIONS)
        self.in_scope = [question for question in self.questions if question.kind != "out_of_scope"]

    def test_ids_are_unique(self):
        identifiers = [question.id for question in self.questions]
        self.assertEqual(len(identifiers), len(set(identifiers)))

    def test_value_questions_have_a_source_answer_and_evidence(self):
        self.assertGreaterEqual(len(self.in_scope), 10)
        for question in self.in_scope:
            with self.subTest(question=question.id):
                self.assertEqual(question.requires, "text")
                self.assertIn(question.kind, ("contract", "table_row"))
                self.assertTrue(question.source.startswith("hop_dong_thue/"))
                self.assertTrue(question.source.endswith(".docx"))
                self.assertTrue(question.question.strip())
                self.assertTrue(question.answer.strip())
                self.assertTrue(question.evidence)
                self.assertTrue(question.answer_evidence)
                self.assertNotIn("out_of_scope", question.kind)

    def test_all_three_sample_contracts_are_covered(self):
        sources = {question.source for question in self.in_scope}

        self.assertEqual(len(sources), 3)
        self.assertTrue(any("A-1205" in source for source in sources))
        self.assertTrue(any("B-0803" in source for source in sources))
        self.assertTrue(any("C-1502" in source for source in sources))

    def test_missing_field_question_expects_not_found(self):
        [missing] = [question for question in self.questions if question.kind == "out_of_scope"]
        self.assertEqual(missing.evidence, [])
        self.assertEqual(missing.source, "")
        self.assertIn("B-0803", missing.question)

    @unittest.skipUnless(CONTRACT_DATA.is_dir(), "local contract samples are not present")
    def test_evidence_is_found_in_the_local_contract_files(self):
        self.assertEqual(find_unsupported(self.in_scope, str(REPO_ROOT / "data")), {})


if __name__ == "__main__":
    unittest.main()
