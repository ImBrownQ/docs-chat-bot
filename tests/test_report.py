import dataclasses
import unittest

from langchain_core.messages import AIMessage

from generation.report import (
    FIELDS,
    NOT_IN_DOCUMENT,
    ReportCell,
    ReportDocument,
    ReportField,
    ReportHighlight,
    ReportRow,
    add_penalty_points,
    build_report,
    shorten_highlights,
)
from generation.report.facts import fact_highlights
from ingestion.ollama import OllamaError
from tests.store_fakes import make_chunk

SOURCE_A = "data/hop_dong_a.pdf"
SOURCE_B = "data/hop_dong_b.pdf"
TITLE_A = "Hợp đồng thuê căn A-1205"
TITLE_B = "Hợp đồng thuê căn B-0803"
TEXT_A = ("Hợp đồng thuê căn A-1205. Tiền thuê 18.000.000 đồng, đặt cọc 36.000.000 đồng, "
          "hết hạn 30/06/2027, bên thuê trả phí quản lý.")
TEXT_B = ("Hợp đồng thuê căn B-0803. Tiền thuê 14.500.000 đồng, đặt cọc 29.000.000 đồng, "
          "hết hạn 31/03/2027.")
REPLY_A = "\n".join([
    "Tiền thuê/tháng: 18.000.000 đồng [1]",
    "Đặt cọc: 36.000.000 đồng [1]",
    "Hết hạn: 30/06/2027 [1]",
    "Phí quản lý: Bên thuê [1]",
])
REPLY_B = "\n".join([
    "Tiền thuê/tháng: 14.500.000 đồng [1]",
    "Đặt cọc: 29.000.000 đồng [1]",
    "Hết hạn: 31/03/2027 [1]",
    "Phí quản lý: Không thấy trong tài liệu",
])
NOT_FOUND_FIELDS = "\n".join(f"{field.label}: Không thấy trong tài liệu" for field in FIELDS)


def make_document(source, title, text, pages=(1,)):
    chunk = dataclasses.replace(make_chunk(0, text), chunk_id=f"{source}#0", source=source, title=title,
                                pages=pages)
    return ReportDocument(source=source, title=title, chunks=(chunk,))


def two_documents():
    return (make_document(SOURCE_A, TITLE_A, TEXT_A, pages=(3,)),
            make_document(SOURCE_B, TITLE_B, TEXT_B, pages=(2,)))


class RecordingChat:
    model = "fake-chat"

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        if not self.replies:
            raise AssertionError("unexpected extra model call")
        return AIMessage(content=self.replies.pop(0))


def user_text(messages):
    return messages[1]["content"]


def report_fixture():
    return build_report(two_documents(), RecordingChat([REPLY_A, REPLY_B]))


class BuildReportTest(unittest.TestCase):
    def test_each_document_field_comes_from_a_cited_chunk(self):
        chat = RecordingChat([REPLY_A, REPLY_B])

        report = build_report(two_documents(), chat)

        self.assertEqual(report.fields, FIELDS)
        self.assertEqual([row.number for row in report.rows], [1, 2])
        first, second = report.rows
        self.assertEqual((first.source, first.title), (SOURCE_A, TITLE_A))
        self.assertEqual([cell.value for cell in first.cells],
                         ["18.000.000 đồng", "36.000.000 đồng", "30/06/2027", "Bên thuê"])
        self.assertTrue(all(cell.found and cell.pages == (3,) for cell in first.cells))
        self.assertEqual([cell.value for cell in second.cells],
                         ["14.500.000 đồng", "29.000.000 đồng", "31/03/2027", NOT_IN_DOCUMENT])
        self.assertEqual((second.cells[-1].found, second.cells[-1].pages), (False, ()))

    def test_highlights_are_computed_from_the_extracted_values(self):
        report = report_fixture()

        self.assertEqual(report.highlights, (
            ReportHighlight("Hợp đồng thuê căn B-0803 không ghi Phí quản lý [2]", (2,)),
            ReportHighlight("Hợp đồng thuê căn A-1205 có Tiền thuê/tháng cao nhất: 18.000.000 đồng [1]", (1,)),
            ReportHighlight("Hợp đồng thuê căn A-1205 có Đặt cọc cao nhất: 36.000.000 đồng [1]", (1,)),
            ReportHighlight("Hợp đồng thuê căn B-0803 có Hết hạn sớm nhất: 31/03/2027 [2]", (2,)),
        ))

    def test_each_document_is_extracted_once_without_a_highlight_model_call(self):
        chat = RecordingChat([REPLY_A, REPLY_B])

        build_report(two_documents(), chat)

        self.assertEqual(len(chat.sent), 2)
        self.assertIn(TEXT_A, user_text(chat.sent[0]))
        self.assertIn(TEXT_B, user_text(chat.sent[1]))

    def test_value_needs_a_valid_citation_to_be_kept(self):
        document = make_document(SOURCE_A, TITLE_A, TEXT_A, pages=(2,))
        reply = "\n".join([
            "Tiền thuê/tháng: 18.000.000 đồng",
            "Đặt cọc: 36.000.000 đồng [9]",
            "Hết hạn: 30/06/2027 [1]",
            "Phí quản lý: Không đề cập [1]",
        ])

        report = build_report((document,), RecordingChat([reply]))

        cells = report.rows[0].cells
        self.assertEqual([cell.value for cell in cells],
                         [NOT_IN_DOCUMENT, NOT_IN_DOCUMENT, "30/06/2027", NOT_IN_DOCUMENT])
        self.assertEqual([cell.found for cell in cells], [False, False, True, False])

    def test_missing_lines_become_not_found(self):
        report = build_report((make_document(SOURCE_A, TITLE_A, TEXT_A),), RecordingChat([""]))

        self.assertTrue(all(cell.value == NOT_IN_DOCUMENT for cell in report.rows[0].cells))

    def test_only_chunks_with_field_hints_are_sent_and_numbers_map_to_them(self):
        chunks = (
            dataclasses.replace(make_chunk(0, "Mục lục chung của hợp đồng."), chunk_id=f"{SOURCE_A}#0"),
            dataclasses.replace(make_chunk(1, "Điều 2: Bên B đặt cọc 36.000.000 đồng."),
                                chunk_id=f"{SOURCE_A}#1", pages=(5,)),
            dataclasses.replace(make_chunk(2, "Thông tin khác không liên quan."), chunk_id=f"{SOURCE_A}#2"),
        )
        document = ReportDocument(SOURCE_A, TITLE_A, chunks)
        reply = "Đặt cọc: 36.000.000 đồng [1]"
        chat = RecordingChat([reply])

        report = build_report((document,), chat)

        self.assertIn("Bên B đặt cọc 36.000.000 đồng", user_text(chat.sent[0]))
        self.assertNotIn("Mục lục chung", user_text(chat.sent[0]))
        self.assertNotIn("Thông tin khác", user_text(chat.sent[0]))
        deposit = report.rows[0].cells[1]
        self.assertEqual((deposit.value, deposit.pages, deposit.found), ("36.000.000 đồng", (5,), True))

    def test_document_without_chunks_is_not_sent_to_the_model(self):
        empty = ReportDocument(SOURCE_A, TITLE_A, ())
        chat = RecordingChat([])

        report = build_report((empty,), chat)

        self.assertEqual(chat.sent, [])
        self.assertTrue(all(not cell.found for cell in report.rows[0].cells))

    def test_ollama_down_raises_ollama_error(self):
        class DownChat:
            model = "fake-chat"

            def invoke(self, messages):
                raise ConnectionError("refused")

        with self.assertRaises(OllamaError) as caught:
            build_report(two_documents(), DownChat())

        self.assertEqual(caught.exception.hint, "ollama serve")


class AdjustReportTest(unittest.TestCase):
    def test_shorter_rewrites_highlights_and_keeps_rows(self):
        report = report_fixture()
        chat = RecordingChat(["- Ngắn gọn: B-0803 rẻ hơn [2]"])

        shorter = shorten_highlights(report, chat)

        self.assertEqual(shorter.rows, report.rows)
        self.assertEqual([highlight.text for highlight in shorter.highlights],
                         ["Ngắn gọn: B-0803 rẻ hơn [2]"])
        self.assertIn("Hợp đồng thuê căn B-0803 không ghi Phí quản lý [2]", user_text(chat.sent[0]))

    def test_shorter_keeps_old_highlights_when_nothing_parses(self):
        report = report_fixture()

        shorter = shorten_highlights(report, RecordingChat(["không theo mẫu"]))

        self.assertEqual(shorter.highlights, report.highlights)

    def test_shorter_keeps_highlights_without_sources_as_they_are(self):
        report = report_fixture()
        note = ReportHighlight("Không tài liệu nào ghi Đặt cọc", ())
        report = dataclasses.replace(report, highlights=(note,) + report.highlights)
        replies = [f"- Ý ngắn {index} [1]" for index in range(1, len(report.highlights))]
        chat = RecordingChat(["\n".join(replies)])

        shorter = shorten_highlights(report, chat)

        self.assertEqual(shorter.highlights[0], note)
        self.assertEqual(len(shorter.highlights), len(report.highlights))
        self.assertNotIn(note.text, user_text(chat.sent[0]))

    def test_shorter_does_not_drop_points_after_penalty_additions(self):
        report = report_fixture()
        extra = tuple(ReportHighlight(f"Điểm thêm {index} [1]", (1,)) for index in range(1, 4))
        six = dataclasses.replace(report, highlights=report.highlights + extra)
        replies = [f"- Ý ngắn {index} [1]" for index in range(1, 7)]
        chat = RecordingChat(["\n".join(replies)])

        shorter = shorten_highlights(six, chat)

        self.assertEqual(len(shorter.highlights), 6)

    def test_penalty_points_come_from_penalty_chunks(self):
        report = report_fixture()
        chunk = dataclasses.replace(make_chunk(0, "Chậm thanh toán sẽ bị phạt 0,05%/ngày."),
                                    chunk_id=f"{SOURCE_A}#penalty", pages=(4,))
        documents = (ReportDocument(SOURCE_A, TITLE_A, (chunk,)),)
        chat = RecordingChat(["- Chậm thanh toán bị phạt 0,05%/ngày [1]"])

        updated = add_penalty_points(report, documents, chat)

        self.assertIn("Chậm thanh toán sẽ bị phạt 0,05%/ngày.", user_text(chat.sent[0]))
        self.assertEqual(updated.highlights[-1].text, "Chậm thanh toán bị phạt 0,05%/ngày [1]")
        self.assertEqual(updated.highlights[-1].sources, (1,))
        self.assertEqual(updated.highlights[:-1], report.highlights)

    def test_penalty_budget_is_applied_per_document(self):
        report = report_fixture()
        long_text = "Chậm thanh toán bị phạt rất nặng. " * 200
        first_penalty = dataclasses.replace(make_chunk(0, long_text), chunk_id=f"{SOURCE_A}#p1")
        second_first = dataclasses.replace(make_chunk(1, long_text), chunk_id=f"{SOURCE_A}#p2")
        second_document = dataclasses.replace(make_chunk(2, "Vi phạm phải bồi thường thiệt hại."),
                                              chunk_id=f"{SOURCE_B}#p1")
        documents = (
            ReportDocument(SOURCE_A, TITLE_A, (first_penalty, second_first)),
            ReportDocument(SOURCE_B, TITLE_B, (second_document,)),
        )
        chat = RecordingChat(["- Bồi thường thiệt hại [2]"])

        add_penalty_points(report, documents, chat)

        prompt = user_text(chat.sent[0])
        self.assertIn("[1] (", prompt)
        self.assertIn("[2] (", prompt)
        self.assertIn("Vi phạm phải bồi thường thiệt hại.", prompt)
        self.assertEqual(prompt.count(long_text), 1)      # doc 1 stops after its first chunk, doc 2 still appears

    def test_penalty_without_matching_chunks_changes_nothing(self):
        report = report_fixture()
        documents = (ReportDocument(SOURCE_A, TITLE_A, ()),)
        chat = RecordingChat([])

        updated = add_penalty_points(report, documents, chat)

        self.assertEqual(updated, report)
        self.assertEqual(chat.sent, [])


class ExtractCitationsTest(unittest.TestCase):
    def test_multiple_citations_keep_the_value(self):
        from generation.report.extract import field_line, parse_cell
        chunks = (make_document(SOURCE_A, TITLE_A, TEXT_A).chunks[0],
                  make_document(SOURCE_B, TITLE_B, TEXT_B).chunks[0])
        response = "\n".join([
            "Tiền thuê/tháng: 18.000.000 đồng [1, 2]",
            "Đặt cọc: 36.000.000 đồng [2, 1]",
        ])

        rent = parse_cell(response, FIELDS[0], chunks)
        deposit = parse_cell(response, FIELDS[1], chunks)

        self.assertEqual((rent.value, rent.found, rent.pages), ("18.000.000 đồng", True, chunks[0].pages))
        self.assertEqual((deposit.value, deposit.found, deposit.pages), ("36.000.000 đồng", True, chunks[1].pages))
        self.assertIsNone(field_line("Tiền thuê/tháng: 18 [1, 2]", "Đặt cọc"))

    def test_markdown_and_numbered_labels_are_read(self):
        from generation.report.extract import parse_cell
        chunk = make_document(SOURCE_A, TITLE_A, TEXT_A).chunks[0]
        response = "\n".join([
            "**Tiền thuê/tháng**: 18.000.000 đồng [1]",
            "1. Đặt cọc: 36.000.000 đồng [1]",
            "**Hết hạn:** 30/06/2027 [1]",
            "Phí quản lý: Bên thuê trả, không có thông tin về mức phí [1]",
        ])

        cells = [parse_cell(response, field, (chunk,)) for field in FIELDS]

        self.assertEqual([cell.value for cell in cells], [
            "18.000.000 đồng", "36.000.000 đồng", "30/06/2027",
            "Bên thuê trả, không có thông tin về mức phí",
        ])
        self.assertTrue(all(cell.found for cell in cells))

    def test_negative_words_only_count_when_the_whole_value_is_negative(self):
        from generation.report.extract import parse_cell
        chunk = make_document(SOURCE_A, TITLE_A, TEXT_A).chunks[0]
        response = "\n".join([
            "Tiền thuê/tháng: Không thấy trong tài liệu",
            "Đặt cọc: Không có thông tin [1]",
            "Hết hạn: Không đề cập [1]",
            "Phí quản lý: Không rõ",
        ])

        cells = [parse_cell(response, field, (chunk,)) for field in FIELDS]

        self.assertEqual([cell.value for cell in cells], [NOT_IN_DOCUMENT] * 4)
        self.assertTrue(all(cell.found for cell in cells) is False)

    def test_negative_start_with_real_information_is_kept(self):
        from generation.report.extract import parse_cell
        chunk = make_document(SOURCE_A, TITLE_A, TEXT_A).chunks[0]
        response = "\n".join([
            "Tiền thuê/tháng: Không rõ nhưng bên thuê trả 500.000 đồng [1]",
            "Đặt cọc: Không áp dụng [1]",
        ])

        rent = parse_cell(response, FIELDS[0], (chunk,))
        deposit = parse_cell(response, FIELDS[1], (chunk,))

        self.assertEqual((rent.value, rent.found), ("Không rõ nhưng bên thuê trả 500.000 đồng", True))
        self.assertEqual((deposit.value, deposit.found), ("Không áp dụng", True))

    def test_empty_value_after_removing_citation_is_not_found(self):
        from generation.report.extract import parse_cell
        chunk = make_document(SOURCE_A, TITLE_A, TEXT_A).chunks[0]

        cell = parse_cell("Tiền thuê/tháng: [1]", FIELDS[0], (chunk,))

        self.assertEqual((cell.value, cell.found), (NOT_IN_DOCUMENT, False))

    def test_extract_prompt_describes_the_management_payer_question(self):
        from generation.report.extract import extract_messages
        chunk = make_document(SOURCE_A, TITLE_A, TEXT_A).chunks[0]

        prompt = extract_messages((chunk,), FIELDS)[1]["content"]

        self.assertIn("Bên nào trả phí quản lý", prompt)


class ContextBudgetTest(unittest.TestCase):
    def test_late_field_chunk_is_kept_when_early_rent_chunks_are_long(self):
        from generation.report.extract import context_chunks
        rent_chunks = tuple(
            dataclasses.replace(make_chunk(index, "Tiền thuê nhà " + "rất dài " * 5),
                                chunk_id=f"{SOURCE_A}#rent-{index}")
            for index in range(4)
        )
        management = dataclasses.replace(make_chunk(9, "Bên thuê trả phí quản lý 500.000 đồng."),
                                         chunk_id=f"{SOURCE_A}#management")
        all_chunks = rent_chunks + (management,)

        chosen = context_chunks(all_chunks, FIELDS, max_field_chars=80, max_chars=320)

        ids = [chunk.chunk_id for chunk in chosen]
        expected_order = [chunk.chunk_id for chunk in all_chunks if chunk.chunk_id in ids]
        self.assertIn(management.chunk_id, ids)
        self.assertIn(rent_chunks[0].chunk_id, ids)
        self.assertEqual(ids, expected_order)
        self.assertLessEqual(sum(len(chunk.text) for chunk in chosen), 320)

    def test_context_never_exceeds_the_total_limit(self):
        from generation.report.extract import context_chunks
        chunks = tuple(
            dataclasses.replace(make_chunk(index, "Tiền thuê " + "x" * 15), chunk_id=f"{SOURCE_A}#rent-{index}")
            for index in range(4)
        ) + tuple(
            dataclasses.replace(make_chunk(index, "Phí quản lý " + "y" * 15), chunk_id=f"{SOURCE_A}#fee-{index}")
            for index in range(4, 8)
        )

        chosen = context_chunks(chunks, FIELDS, max_field_chars=100, max_chars=100)

        self.assertTrue(chosen)
        self.assertLessEqual(sum(len(chunk.text) for chunk in chosen), 100)


class HighlightParsingTest(unittest.TestCase):
    def test_unknown_or_missing_sources_are_dropped_and_combined_citations_kept(self):
        from generation.report.highlights import parse_highlights

        parsed = parse_highlights(
            "- Ý đúng [1]\n- Ý sai [9]\n- Ý không nguồn\n* Ý khác [2]\n- Ý gộp [1, 2]",
            documents_count=2, limit=None)

        self.assertEqual([highlight.text for highlight in parsed],
                         ["Ý đúng [1]", "Ý khác [2]", "Ý gộp [1, 2]"])
        self.assertEqual([highlight.sources for highlight in parsed], [(1,), (2,), (1, 2)])


class FactParsingTest(unittest.TestCase):
    def test_amounts_and_dates_are_parsed_for_comparison(self):
        from generation.report.facts import parse_amount, parse_date

        self.assertEqual(parse_amount("18.000.000 đồng/tháng"), 18_000_000)
        self.assertEqual(parse_amount("14,5 triệu đồng"), 14_500_000)
        self.assertEqual(parse_amount("$1.500/tháng"), 1500)
        self.assertEqual(parse_amount("USD 1.500"), 1500)
        self.assertEqual(parse_amount("18.000.000 đồng/tháng (chưa gồm VAT)"), 18_000_000)
        self.assertEqual(parse_amount("36.000.000 đồng (2 tháng tiền thuê)"), 36_000_000)
        self.assertEqual(parse_amount("36.000.000 đồng, bằng 02 tháng tiền thuê"), 36_000_000)
        self.assertEqual(parse_amount("36.000.000 đồng tương đương 2 tháng tiền thuê"), 36_000_000)
        self.assertEqual(parse_amount("55.000.000 đồng (năm mươi lăm triệu đồng)"), 55_000_000)
        self.assertEqual(parse_amount("100.000.000 đồng (một trăm triệu đồng)"), 100_000_000)
        self.assertEqual(parse_amount("100.000.000 đồng (theo hợp đồng)"), 100_000_000)
        self.assertEqual(parse_amount("100.000.000 đồng một trăm triệu đồng"), 100_000_000)
        self.assertIsNone(parse_amount("18.000.000 đồng (chưa VAT)/quý"))
        self.assertIsNone(parse_amount("18.000.000 đồng, mỗi quý"))
        self.assertIsNone(parse_amount("1.500 AUD"))
        self.assertIsNone(parse_amount("1.500 aud"))
        self.assertIsNone(parse_amount("60.000.000 đồng/đêm"))
        self.assertIsNone(parse_amount("60.000.000 đồng một lần"))
        self.assertIsNone(parse_amount("18.000.000 đồng cho 12 tháng"))
        self.assertIsNone(parse_amount("1000 đến 2000"))
        self.assertIsNone(parse_amount("30/06/2027"))
        self.assertIsNone(parse_amount("Bên thuê"))
        self.assertEqual(str(parse_date("30 tháng 06 năm 2027")), "2027-06-30")
        self.assertEqual(str(parse_date("31/03/2027")), "2027-03-31")
        self.assertEqual(str(parse_date("Từ 01/01/2025 đến 31/12/2026")), "2026-12-31")
        self.assertEqual(str(parse_date("Từ 01/06/2025 đến 30/06/2026")), "2026-06-30")
        self.assertEqual(str(parse_date("12 tháng kể từ 01/06/2025 đến 31/05/2026")), "2026-05-31")
        self.assertIsNone(parse_date("12 tháng kể từ 01/06/2025"))
        self.assertIsNone(parse_date("24 tháng kể từ ngày 01/01/2025"))
        self.assertIsNone(parse_date("24 tháng kể từ ngày ký 01/01/2025"))
        self.assertIsNone(parse_date("Bắt đầu 01/01/2025, thời hạn 24 tháng"))
        self.assertIsNone(parse_date("01/01/2025 (thời hạn 24 tháng)"))
        self.assertIsNone(parse_date("Bắt đầu 01/01/2025, thời hạn một năm"))
        self.assertIsNone(parse_date("01/01/2025 (mười hai tháng)"))
        self.assertIsNone(parse_date("18.000.000 đồng"))

    def test_period_words_before_or_inside_brackets_make_the_amount_unusable(self):
        from generation.report.facts import parse_amount

        for text in (
            "Mỗi quý 60.000.000 đồng",
            "Hàng quý: 60.000.000 đồng",
            "3 tháng: 60.000.000 đồng",
            "60.000.000 đồng (3 tháng)",
            "60.000.000 đồng (quý)",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse_amount(text))

    def test_payment_schedule_after_an_explicit_period_keeps_the_amount(self):
        from generation.report.facts import parse_amount

        for text in (
            "18.000.000 đồng/tháng, thanh toán trước ngày 05 hàng tháng",
            "18.000.000 đồng/tháng, thanh toán hàng quý",
            "18.000.000 đồng/tháng, tăng 5% mỗi năm",
        ):
            with self.subTest(text=text):
                self.assertEqual(parse_amount(text), 18_000_000)

    def test_real_expiry_dates_with_duration_or_notice_are_kept(self):
        from generation.report.facts import parse_date

        self.assertEqual(str(parse_date("24 tháng, đến hết ngày 31/12/2025")), "2025-12-31")
        self.assertEqual(str(parse_date("31/12/2025, báo trước 30 ngày")), "2025-12-31")

    def test_start_date_without_an_end_date_is_not_parsed(self):
        from generation.report.facts import parse_date

        self.assertIsNone(parse_date("Bắt đầu 01/01/2025"))
        self.assertIsNone(parse_date("Bắt đầu từ ngày 01/01/2025"))

    def test_date_prefix_variants_are_recognized(self):
        from generation.report.facts import parse_date

        self.assertIsNone(parse_date("Ngày ký: 01/01/2025"))
        self.assertIsNone(parse_date("Ký ngày 01/01/2025"))
        self.assertEqual(str(parse_date("24 tháng, hết hạn: 31/12/2025")), "2025-12-31")
        self.assertEqual(str(parse_date("24 tháng, kết thúc vào 31/12/2025")), "2025-12-31")

    def test_word_periods_and_period_notes_make_the_amount_unusable(self):
        from generation.report.facts import parse_amount

        for text in (
            "60.000.000 đồng (ba tháng)",
            "ba tháng: 60.000.000 đồng",
            "18.000.000 đồng 3 tháng, chưa VAT",
            "Tiền thuê (tính theo quý) 60.000.000 đồng",
            "60.000.000 đồng (tính theo quý)",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse_amount(text))


class FactComparisonTest(unittest.TestCase):
    EXPIRY = ReportField("expiry", "Hết hạn", ())

    def expiry_rows(self, first, second):
        return (
            ReportRow(1, SOURCE_A, TITLE_A, (ReportCell(first, (), True),)),
            ReportRow(2, SOURCE_B, TITLE_B, (ReportCell(second, (), True),)),
        )

    def test_expiry_compares_end_dates(self):
        rows = self.expiry_rows("Từ 01/01/2025 đến 31/12/2026", "Từ 01/06/2025 đến 30/06/2026")

        highlights = fact_highlights(rows, (self.EXPIRY,))

        self.assertEqual(highlights, (
            ReportHighlight(f"{TITLE_B} có Hết hạn sớm nhất: Từ 01/06/2025 đến 30/06/2026 [2]", (2,)),
        ))

    def rent_rows(self, first, second):
        field = ReportField("rent", "Tiền thuê/tháng", ())
        rows = (
            ReportRow(1, SOURCE_A, TITLE_A, (ReportCell(first, (), True),)),
            ReportRow(2, SOURCE_B, TITLE_B, (ReportCell(second, (), True),)),
        )
        return fact_highlights(rows, (field,))

    def test_amounts_in_different_currencies_are_not_compared(self):
        self.assertEqual(self.rent_rows("18.000.000 đồng/tháng", "1.500 USD/tháng"), ())

    def test_amounts_in_different_periods_are_not_compared(self):
        self.assertEqual(self.rent_rows("60.000.000 đồng/quý", "18.000.000 đồng/tháng"), ())

    def test_amounts_with_the_same_currency_and_period_are_compared(self):
        highlights = self.rent_rows("1.500 USD/tháng", "2.000 USD/tháng")

        self.assertEqual(highlights, (
            ReportHighlight(f"{TITLE_B} có Tiền thuê/tháng cao nhất: 2.000 USD/tháng [2]", (2,)),
        ))

    def test_start_dates_are_not_compared_as_expiry(self):
        rows = self.expiry_rows("12 tháng kể từ 01/06/2025", "31/12/2025")

        self.assertEqual(fact_highlights(rows, (self.EXPIRY,)), ())

    def test_other_start_date_wordings_are_not_compared_as_expiry(self):
        pairs = (
            ("24 tháng kể từ ngày ký 01/01/2025", "30/06/2026"),
            ("Bắt đầu 01/01/2025, thời hạn 24 tháng", "30/06/2026"),
            ("01/01/2025 (thời hạn 24 tháng)", "30/06/2026"),
            ("Bắt đầu 01/01/2025, thời hạn một năm", "30/06/2026"),
            ("01/01/2025 (mười hai tháng)", "30/06/2026"),
        )
        for first, second in pairs:
            with self.subTest(first=first):
                rows = self.expiry_rows(first, second)
                self.assertEqual(fact_highlights(rows, (self.EXPIRY,)), ())

    def test_unrecognized_amount_units_are_not_compared(self):
        pairs = (
            ("60.000.000 đồng/3 tháng", "18.000.000 đồng"),
            ("60.000.000 đồng theo quý", "18.000.000 đồng hàng tháng"),
            ("60.000.000 đồng/đêm", "18.000.000 đồng/tháng"),
            ("60.000.000 đồng một lần", "18.000.000 đồng/tháng"),
            ("60.000.000 đồng mỗi giờ", "18.000.000 đồng/tháng"),
            ("$1.500/tháng", "18 triệu/tháng"),
            ("USD 1.500", "18.000.000"),
            ("1.500 aud", "18.000.000 đồng"),
        )
        for first, second in pairs:
            with self.subTest(first=first, second=second):
                self.assertEqual(self.rent_rows(first, second), ())

    def test_amount_note_with_three_letter_word_is_still_compared(self):
        highlights = self.rent_rows("18.000.000 đồng/tháng (chưa gồm VAT)", "20.000.000 đồng/tháng")

        self.assertEqual(highlights, (
            ReportHighlight(f"{TITLE_B} có Tiền thuê/tháng cao nhất: 20.000.000 đồng/tháng [2]", (2,)),
        ))

    def test_vietnamese_scale_without_currency_is_compared_as_vnd(self):
        highlights = self.rent_rows("18 triệu/tháng", "20.000.000 đồng/tháng")

        self.assertEqual(highlights, (
            ReportHighlight(f"{TITLE_B} có Tiền thuê/tháng cao nhất: 20.000.000 đồng/tháng [2]", (2,)),
        ))

    def test_missing_period_uses_the_field_period(self):
        highlights = self.rent_rows("18.000.000 đồng/tháng", "20.000.000 đồng")

        self.assertEqual(highlights, (
            ReportHighlight(f"{TITLE_B} có Tiền thuê/tháng cao nhất: 20.000.000 đồng [2]", (2,)),
        ))

    def test_singular_periods_are_normalized(self):
        for period in ("01 tháng", "1 tháng"):
            with self.subTest(period=period):
                second = f"20.000.000 đồng/{period}"
                highlights = self.rent_rows("18.000.000 đồng/tháng", second)

                self.assertEqual(highlights, (
                    ReportHighlight(f"{TITLE_B} có Tiền thuê/tháng cao nhất: {second} [2]", (2,)),
                ))

    def note_rows(self, field, first, second):
        rows = (
            ReportRow(1, SOURCE_A, TITLE_A, (ReportCell(first, (), True),)),
            ReportRow(2, SOURCE_B, TITLE_B, (ReportCell(second, (), True),)),
        )
        return fact_highlights(rows, (field,))

    def test_amount_notes_do_not_hide_valid_comparisons(self):
        deposit = ReportField("deposit", "Đặt cọc", ())
        cases = (
            ("36.000.000 đồng (2 tháng tiền thuê)", "54.000.000 đồng",
             ReportHighlight(f"{TITLE_B} có Đặt cọc cao nhất: 54.000.000 đồng [2]", (2,))),
            ("36.000.000 đồng, bằng 02 tháng tiền thuê", "54.000.000 đồng",
             ReportHighlight(f"{TITLE_B} có Đặt cọc cao nhất: 54.000.000 đồng [2]", (2,))),
            ("36.000.000 đồng tương đương 2 tháng tiền thuê", "54.000.000 đồng",
             ReportHighlight(f"{TITLE_B} có Đặt cọc cao nhất: 54.000.000 đồng [2]", (2,))),
            ("55.000.000 đồng (năm mươi lăm triệu đồng)", "36.000.000 đồng",
             ReportHighlight(f"{TITLE_A} có Đặt cọc cao nhất: 55.000.000 đồng (năm mươi lăm triệu đồng) [1]",
                             (1,))),
            ("100.000.000 đồng (một trăm triệu đồng)", "80.000.000 đồng",
             ReportHighlight(f"{TITLE_A} có Đặt cọc cao nhất: 100.000.000 đồng (một trăm triệu đồng) [1]", (1,))),
        )
        for first, second, expected in cases:
            with self.subTest(first=first):
                self.assertEqual(self.note_rows(deposit, first, second), (expected,))

    def test_period_after_a_note_is_still_not_compared(self):
        pairs = (
            ("18.000.000 đồng (chưa VAT)/quý", "20.000.000 đồng/tháng"),
            ("18.000.000 đồng, mỗi quý", "20.000.000 đồng/tháng"),
        )
        for first, second in pairs:
            with self.subTest(first=first):
                self.assertEqual(self.rent_rows(first, second), ())

    def test_period_before_or_inside_brackets_is_not_compared_as_monthly_rent(self):
        pairs = (
            ("Mỗi quý 60.000.000 đồng", "18.000.000 đồng/tháng"),
            ("Hàng quý: 60.000.000 đồng", "18.000.000 đồng/tháng"),
            ("3 tháng: 60.000.000 đồng", "18.000.000 đồng/tháng"),
            ("60.000.000 đồng (3 tháng)", "18.000.000 đồng/tháng"),
            ("60.000.000 đồng (quý)", "18.000.000 đồng/tháng"),
        )
        for first, second in pairs:
            with self.subTest(first=first):
                self.assertEqual(self.rent_rows(first, second), ())

    def test_payment_schedule_after_the_rent_keeps_the_comparison(self):
        cases = (
            "18.000.000 đồng/tháng, thanh toán trước ngày 05 hàng tháng",
            "18.000.000 đồng/tháng, thanh toán hàng quý",
            "18.000.000 đồng/tháng, tăng 5% mỗi năm",
        )
        for first in cases:
            with self.subTest(first=first):
                highlights = self.rent_rows(first, "22.000.000 đồng/tháng")
                self.assertEqual(highlights, (
                    ReportHighlight(f"{TITLE_B} có Tiền thuê/tháng cao nhất: 22.000.000 đồng/tháng [2]", (2,)),
                ))

    def test_expiry_dates_with_duration_or_notice_are_still_compared(self):
        cases = (
            "24 tháng, đến hết ngày 31/12/2025",
            "31/12/2025, báo trước 30 ngày",
        )
        for first in cases:
            with self.subTest(first=first):
                highlights = fact_highlights(self.expiry_rows(first, "30/06/2026"), (self.EXPIRY,))
                self.assertEqual(highlights, (
                    ReportHighlight(f"{TITLE_A} có Hết hạn sớm nhất: {first} [1]", (1,)),
                ))

    def test_start_date_only_cell_is_not_compared_as_expiry(self):
        highlights = fact_highlights(self.expiry_rows("Bắt đầu 01/01/2025", "30/06/2026"), (self.EXPIRY,))

        self.assertEqual(highlights, ())

    def test_other_start_date_wordings_without_duration_are_not_compared(self):
        for first in ("Ngày ký: 01/01/2025", "Ký ngày 01/01/2025"):
            with self.subTest(first=first):
                highlights = fact_highlights(self.expiry_rows(first, "30/06/2026"), (self.EXPIRY,))
                self.assertEqual(highlights, ())

    def test_expiry_prefix_variants_are_compared(self):
        cases = (
            "24 tháng, hết hạn: 31/12/2025",
            "24 tháng, kết thúc vào 31/12/2025",
        )
        for first in cases:
            with self.subTest(first=first):
                highlights = fact_highlights(self.expiry_rows(first, "30/06/2026"), (self.EXPIRY,))
                self.assertEqual(highlights, (
                    ReportHighlight(f"{TITLE_A} có Hết hạn sớm nhất: {first} [1]", (1,)),
                ))

    def test_word_periods_and_period_notes_are_not_compared_as_monthly_rent(self):
        pairs = (
            ("60.000.000 đồng (ba tháng)", "18.000.000 đồng/tháng"),
            ("ba tháng: 60.000.000 đồng", "18.000.000 đồng/tháng"),
            ("18.000.000 đồng 3 tháng, chưa VAT", "18.000.000 đồng/tháng"),
            ("Tiền thuê (tính theo quý) 60.000.000 đồng", "18.000.000 đồng/tháng"),
        )
        for first, second in pairs:
            with self.subTest(first=first):
                self.assertEqual(self.rent_rows(first, second), ())


if __name__ == "__main__":
    unittest.main()
