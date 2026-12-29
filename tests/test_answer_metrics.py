import dataclasses
import unittest

from eval.answer_metrics import OUT_OF_SCOPE, failed_row, measure
from eval.question import Question
from generation.answer import Answer
from generation.prompt import NOT_FOUND
from tests.store_fakes import make_chunk


def make_question(evidence, kind="note", source="a.pdf", answer_evidence=None, text="Làm tại nhà mấy ngày?"):
    return Question(id="q1", question=text, answer="Hai ngày", source=source,
                    evidence=evidence, kind=kind, requires="text", answer_evidence=answer_evidence or [])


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

    def test_searched_and_search_query_fields(self):
        answer = make_answer("Hai ngày [1].")
        row = measure(make_question(["hai ngày"]), answer, 1.0)

        self.assertTrue(row["searched"])
        self.assertEqual(row["search_query"], "Làm tại nhà mấy ngày?")

        rewritten = dataclasses.replace(answer, rewritten_question="Chính sách làm tại nhà mấy ngày?")
        row = measure(make_question(["hai ngày"]), rewritten, 1.0)

        self.assertTrue(row["searched"])
        self.assertEqual(row["search_query"], "Chính sách làm tại nhà mấy ngày?")

    def test_direct_reply_without_chunks_is_not_searched(self):
        answer = Answer(text="Chào bạn!", citations=(), cited=False, not_found=False, chunks=())

        row = measure(make_question([]), answer, 1.0)

        self.assertFalse(row["searched"])
        self.assertEqual(row["search_query"], "")

    def test_not_found_answer_marks_searched(self):
        row = measure(make_question(["hai ngày"]), make_answer(NOT_FOUND), 1.0)

        self.assertTrue(row["searched"])
        self.assertEqual(row["search_query"], "Làm tại nhà mấy ngày?")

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


class AnswerEvidenceTest(unittest.TestCase):
    def test_table_answer_without_column_names_is_correct(self):
        question = make_question(["Mã dịch vụ", "Số chuyến", "Đơn giá VNĐ", "GH-NV", "24", "180000"],
                                 kind="table_row", answer_evidence=["24", "180000"])
        answer = make_answer("GH-NV có 24 chuyến, đơn giá 180.000 đồng [1].",
                             chunk_text="Mã dịch vụ | Số chuyến | Đơn giá VNĐ\nGH-NV | 24 | 180000")

        row = measure(question, answer, 1.0)

        self.assertTrue(row["answer_correct"])
        self.assertEqual(row["answer_evidence"], 1.0)
        self.assertTrue(row["retrieved"])      # retrieval still needs the column names

    def test_wrong_value_is_still_wrong(self):
        question = make_question(["Số chuyến", "24"], kind="table_row", answer_evidence=["24", "180000"])

        row = measure(question, make_answer("Có 124 chuyến, đơn giá 180.000 đồng [1]."), 1.0)

        self.assertFalse(row["answer_correct"])
        self.assertEqual(row["answer_evidence"], 0.5)

    def test_citation_number_is_not_a_value(self):
        question = make_question(["Số chuyến", "2"], kind="table_row", answer_evidence=["2", "95000"])

        row = measure(question, make_answer("Có 3 chuyến, đơn giá 95.000 đồng [2]."), 1.0)

        self.assertFalse(row["answer_correct"])
        self.assertEqual(row["answer_evidence"], 0.5)

    def test_value_echoed_from_the_question_does_not_count(self):
        question = make_question(["Giờ bố trí", "Giờ hướng dẫn", "8", "3"], kind="table_row",
                                 answer_evidence=["8", "3"], text=(
            "Trong 'Hội nhập 3 ngày', Giờ bố trí và Giờ hướng dẫn của Mốc 'Ngày 3' là bao nhiêu?"))

        wrong = measure(question, make_answer("Mốc 'Ngày 3' có 8 giờ bố trí và 5 giờ hướng dẫn [1]."), 1.0)
        right = measure(question, make_answer("Ngày 3: 8 giờ bố trí, 3 giờ hướng dẫn [1]."), 1.0)

        self.assertFalse(wrong["answer_correct"])
        self.assertTrue(right["answer_correct"])

    def test_echo_removal_keeps_longer_values(self):
        question = make_question(["Tuần 12", "40"], kind="table_row", answer_evidence=["Tuần 12", "40"],
                                 text="Trong 'Lịch', Giờ của Mốc 'Tuần 1' là bao nhiêu?")

        row = measure(question, make_answer("Tuần 1 không có; Tuần 12: 40 giờ [1]."), 1.0)

        self.assertTrue(row["answer_correct"])

    def test_sentence_evidence_matches_without_its_final_period(self):
        question = make_question(["Chốt sổ vào tuần 51."])

        row = measure(question, make_answer("Chốt sổ vào tuần 51 [1]."), 1.0)

        self.assertTrue(row["answer_correct"])

    def test_without_answer_evidence_the_evidence_is_used(self):
        row = measure(make_question(["hai ngày", "mỗi tuần"], answer_evidence=[]), make_answer("Hai ngày [1]."), 1.0)

        self.assertEqual(row["answer_evidence"], 0.5)


class FailedRowTest(unittest.TestCase):
    def test_error_row_keeps_the_question_and_has_no_scores(self):
        row = failed_row(make_question(["hai ngày"]), "timeout", 300.0)

        self.assertEqual((row["id"], row["error"], row["seconds"]), ("q1", "timeout", 300.0))
        self.assertIsNone(row["answer_correct"])
        self.assertIsNone(row["judge_correct"])     # only eval.rescore --judge fills it
        self.assertIsNone(row["retrieved"])
        self.assertIsNone(row["searched"])
        self.assertEqual(row["search_query"], "")


if __name__ == "__main__":
    unittest.main()
