import dataclasses
import unittest

from eval.answer_metrics import OUT_OF_SCOPE, failed_row, measure
from eval.question import Question
from generation.answer import Answer
from generation.prompt import NOT_FOUND
from tests.test_search import make_chunk


def make_question(evidence, kind="note", source="a.pdf"):
    return Question(id="q1", question="Làm tại nhà mấy ngày?", answer="Hai ngày", source=source,
                    evidence=evidence, kind=kind, requires="text")


def make_answer(text, chunk_text="Nhân viên làm việc tại nhà hai ngày mỗi tuần.", cited_source="data/a.pdf"):
    chunk = make_chunk(0, chunk_text)
    cited = dataclasses.replace(chunk, source=cited_source)
    not_found = text == NOT_FOUND
    citations = () if not_found else ((1, cited),)
    return Answer(text=text, citations=citations, cited=bool(citations) or not_found,
                  not_found=not_found, chunks=(chunk,))


class MeasureTest(unittest.TestCase):
    def test_full_evidence_in_answer_is_correct(self):
        row = measure(make_question(["hai ngày", "mỗi tuần"]), make_answer("Hai ngày mỗi tuần [1]."), 1.5)

        self.assertEqual(row["answer_evidence"], 1.0)
        self.assertTrue(row["answer_correct"])
        self.assertTrue(row["retrieved"])
        self.assertTrue(row["cited_right_source"])
        self.assertEqual(row["seconds"], 1.5)
        self.assertEqual((row["id"], row["kind"], row["requires"]), ("q1", "note", "text"))

    def test_half_evidence_is_not_correct(self):
        row = measure(make_question(["hai ngày", "mỗi tuần"]), make_answer("Hai ngày [1]."), 1.0)

        self.assertEqual(row["answer_evidence"], 0.5)
        self.assertFalse(row["answer_correct"])

    def test_answer_evidence_ignores_case(self):
        row = measure(make_question(["hai ngày"]), make_answer("Hai ngày [1]."), 1.0)

        self.assertTrue(row["answer_correct"])

    def test_thousands_separator_does_not_matter(self):
        question = make_question(["180000"])
        answer = make_answer("Phí là 180.000 đồng [1].", chunk_text="Phí 180000 đồng.")

        self.assertTrue(measure(question, answer, 1.0)["answer_correct"])

    def test_not_found_answer_scores_zero(self):
        row = measure(make_question(["hai ngày"]), make_answer(NOT_FOUND), 1.0)

        self.assertEqual(row["answer_evidence"], 0.0)
        self.assertTrue(row["not_found"])
        self.assertFalse(row["cited_right_source"])

    def test_not_found_answer_is_not_counted_for_citations(self):
        self.assertIsNone(measure(make_question(["hai ngày"]), make_answer(NOT_FOUND), 1.0)["cited"])

    def test_retrieval_ignores_case_like_the_answer(self):
        answer = make_answer("Giám đốc Điều hành [1].", chunk_text="Phê duyệt: GIÁM ĐỐC ĐIỀU HÀNH")

        row = measure(make_question(["Giám đốc Điều hành"]), answer, 1.0)

        self.assertTrue(row["retrieved"])
        self.assertTrue(row["answer_correct"])

    def test_question_without_evidence_is_never_correct(self):
        row = measure(make_question([]), make_answer("Hai ngày [1]."), 1.0)

        self.assertFalse(row["answer_correct"])
        self.assertFalse(row["retrieved"])

    def test_answer_citing_nothing_has_wrong_source(self):
        answer = dataclasses.replace(make_answer("Hai ngày."), citations=(), cited=False)

        self.assertFalse(measure(make_question(["hai ngày"]), answer, 1.0)["cited_right_source"])

    def test_evidence_missing_from_found_chunks_is_not_retrieved(self):
        row = measure(make_question(["ba ngày"]), make_answer("Ba ngày [1]."), 1.0)

        self.assertFalse(row["retrieved"])

    def test_citation_of_another_file_is_wrong_source(self):
        answer = make_answer("Hai ngày [1].", cited_source="data/b.pdf")

        self.assertFalse(measure(make_question(["hai ngày"]), answer, 1.0)["cited_right_source"])

    def test_source_in_a_subfolder_of_data(self):
        question = make_question(["hai ngày"], source="golden/a.pdf")
        answer = make_answer("Hai ngày [1].", cited_source="data/golden/a.pdf")

        self.assertTrue(measure(question, answer, 1.0)["cited_right_source"])

    def test_out_of_scope_is_correct_only_when_not_found(self):
        question = make_question([], kind=OUT_OF_SCOPE, source="")

        refused = measure(question, make_answer(NOT_FOUND), 1.0)
        invented = measure(question, make_answer("Giá vé là 1 triệu [1]."), 1.0)

        self.assertTrue(refused["answer_correct"])
        self.assertFalse(invented["answer_correct"])
        self.assertIsNone(refused["retrieved"])
        self.assertIsNone(refused["answer_evidence"])
        self.assertIsNone(refused["cited_right_source"])


class FailedRowTest(unittest.TestCase):
    def test_error_row_keeps_the_question_and_has_no_scores(self):
        row = failed_row(make_question(["hai ngày"]), "timeout", 300.0)

        self.assertEqual((row["id"], row["error"], row["seconds"]), ("q1", "timeout", 300.0))
        self.assertIsNone(row["answer_correct"])
        self.assertIsNone(row["retrieved"])


if __name__ == "__main__":
    unittest.main()
