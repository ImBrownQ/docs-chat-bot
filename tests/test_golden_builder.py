import unittest

from eval.golden_builder import build_questions, split_sentences, summary_phrases

ENTRY = {
    "path": "x.pdf", "format": "pdf", "title": "Hóa đơn", "mode": "native_then_image",
    "summary": "Câu một. Câu hai.", "note": "Cước 6.590.000 đồng.",
    "heads": ["Mã", "Số chuyến", "Đơn giá"], "rows": [["GH-NV", 24, 180000]],
    "scan": "PL-104",
}


def by_kind(questions, kind):
    return [question for question in questions if question.kind == kind]


class TestBuildQuestions(unittest.TestCase):
    def test_sentences(self):
        self.assertEqual(split_sentences("Cước 6.590.000 đồng. Không có chữ ký."),
                         ["Cước 6.590.000 đồng.", "Không có chữ ký."])

    def test_summary_phrases_span_the_whole_summary(self):
        summary = "Chuyến giao nội vùng tháng 11 được đối soát. Người mua trả trong 15 ngày kể từ ngày nhận."
        self.assertEqual(summary_phrases(summary),
                         ["Chuyến giao nội vùng", "11 được đối soát", "kể từ ngày nhận"])

    def test_short_summary_has_no_duplicate_phrases(self):
        self.assertEqual(summary_phrases("Đơn vị VNĐ."), ["Đơn vị VNĐ"])

    def test_summary_question_uses_phrases(self):
        question = by_kind(build_questions([ENTRY], "set"), "summary")[0]
        self.assertEqual(question.evidence, ["Câu một", "Câu hai"])
        self.assertEqual(question.answer, ENTRY["summary"])

    def test_table_row_question(self):
        question = by_kind(build_questions([ENTRY], "set"), "table_row")[0]
        self.assertEqual(question.evidence, ["Mã", "Số chuyến", "Đơn giá", "GH-NV", "24", "180000"])
        self.assertEqual(question.source, "set/x.pdf")
        self.assertEqual(question.requires, "text")
        self.assertIn("GH-NV", question.question)
        self.assertEqual(question.answer, "Số chuyến: 24; Đơn giá: 180000")

    def test_table_row_answer_evidence_is_only_the_asked_values(self):
        question = by_kind(build_questions([ENTRY], "set"), "table_row")[0]
        self.assertEqual(question.answer_evidence, ["24", "180000"])

    def test_code_questions_answer_with_their_evidence(self):
        entry = dict(ENTRY, format="xlsx", ledger={"sheet": "Nhật ký", "first_id": "A-1", "last_id": "A-9"})
        questions = build_questions([entry], "set")
        for kind in ("appendix_code", "ledger"):
            for question in by_kind(questions, kind):
                self.assertEqual(question.answer_evidence, question.evidence)

    def test_prose_questions_have_no_answer_evidence(self):
        questions = build_questions([ENTRY], "set")
        for kind in ("summary", "note"):
            self.assertEqual(by_kind(questions, kind)[0].answer_evidence, [])

    def test_native_chart_has_no_category_column_title(self):
        entry = dict(ENTRY, format="pptx", metric_object="native_chart")
        question = by_kind(build_questions([entry], "set"), "table_row")[0]
        self.assertEqual(question.evidence, ["Số chuyến", "Đơn giá", "GH-NV", "24", "180000"])

    def test_appendix_code_needs_ocr(self):
        question = by_kind(build_questions([ENTRY], "set"), "appendix_code")[0]
        self.assertEqual(question.requires, "ocr")
        self.assertEqual(question.evidence, ["PL-104"])

    def test_image_only_file_needs_ocr_for_everything(self):
        entry = dict(ENTRY, mode="image_only")
        questions = build_questions([entry], "set")
        self.assertEqual({question.requires for question in questions}, {"ocr"})

    def test_ledger_questions(self):
        entry = dict(ENTRY, format="xlsx", ledger={"sheet": "Nhật ký", "first_id": "A-1", "last_id": "A-9"})
        evidence = [question.evidence for question in by_kind(build_questions([entry], "set"), "ledger")]
        self.assertEqual(evidence, [["A-1"], ["A-9"]])

    def test_known_dataset_discrepancies(self):
        truncated = dict(ENTRY, path="gs_pdf_07_phieu_kiem_tra_scan_ocr.pdf")
        summary = by_kind(build_questions([truncated], "set"), "summary")[0]
        self.assertEqual(summary.requires, "ocr")
        absent = dict(ENTRY, path="gs_xlsx_01_cong_no_phai_thu.xlsx")
        self.assertEqual(by_kind(build_questions([absent], "set"), "summary"), [])

    def test_ids_are_unique(self):
        questions = build_questions([ENTRY, dict(ENTRY, path="y.pdf")], "set")
        identifiers = [question.id for question in questions]
        self.assertEqual(len(identifiers), len(set(identifiers)))


if __name__ == "__main__":
    unittest.main()
