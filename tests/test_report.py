import dataclasses
import unittest

from langchain_core.messages import AIMessage

from generation.report import (
    FIELDS,
    NOT_IN_DOCUMENT,
    ReportDocument,
    ReportHighlight,
    add_penalty_points,
    build_report,
    shorten_highlights,
)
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
HIGHLIGHTS = "- B-0803 có tiền thuê thấp hơn [2]\n- A-1205 có phí quản lý do bên thuê trả [1]"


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
    return build_report(two_documents(), RecordingChat([REPLY_A, REPLY_B, HIGHLIGHTS]))


class BuildReportTest(unittest.TestCase):
    def test_each_document_field_comes_from_a_cited_chunk(self):
        chat = RecordingChat([REPLY_A, REPLY_B, HIGHLIGHTS])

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

    def test_highlights_keep_their_document_numbers(self):
        report = report_fixture()

        self.assertEqual(report.highlights, (
            ReportHighlight("B-0803 có tiền thuê thấp hơn [2]", (2,)),
            ReportHighlight("A-1205 có phí quản lý do bên thuê trả [1]", (1,)),
        ))

    def test_each_document_is_extracted_and_compared_once(self):
        chat = RecordingChat([REPLY_A, REPLY_B, HIGHLIGHTS])

        build_report(two_documents(), chat)

        self.assertEqual(len(chat.sent), 3)
        self.assertIn(TEXT_A, user_text(chat.sent[0]))
        self.assertIn(TEXT_B, user_text(chat.sent[1]))
        self.assertIn(TITLE_B, user_text(chat.sent[2]))
        self.assertIn("14.500.000 đồng", user_text(chat.sent[2]))

    def test_value_needs_a_valid_citation_to_be_kept(self):
        document = make_document(SOURCE_A, TITLE_A, TEXT_A, pages=(2,))
        reply = "\n".join([
            "Tiền thuê/tháng: 18.000.000 đồng",
            "Đặt cọc: 36.000.000 đồng [9]",
            "Hết hạn: 30/06/2027 [1]",
            "Phí quản lý: Không đề cập [1]",
        ])

        report = build_report((document,), RecordingChat([reply, ""]))

        cells = report.rows[0].cells
        self.assertEqual([cell.value for cell in cells],
                         [NOT_IN_DOCUMENT, NOT_IN_DOCUMENT, "30/06/2027", NOT_IN_DOCUMENT])
        self.assertEqual([cell.found for cell in cells], [False, False, True, False])

    def test_missing_lines_become_not_found(self):
        report = build_report((make_document(SOURCE_A, TITLE_A, TEXT_A),), RecordingChat(["", ""]))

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
        chat = RecordingChat([reply, ""])

        report = build_report((document,), chat)

        self.assertIn("Bên B đặt cọc 36.000.000 đồng", user_text(chat.sent[0]))
        self.assertNotIn("Mục lục chung", user_text(chat.sent[0]))
        self.assertNotIn("Thông tin khác", user_text(chat.sent[0]))
        deposit = report.rows[0].cells[1]
        self.assertEqual((deposit.value, deposit.pages, deposit.found), ("36.000.000 đồng", (5,), True))

    def test_highlight_with_unknown_or_no_source_is_dropped(self):
        replies = [NOT_FOUND_FIELDS, NOT_FOUND_FIELDS,
                   "- Ý đúng [1]\n- Ý sai [9]\n- Ý không nguồn\n* Ý khác [2]"]

        report = build_report(two_documents(), RecordingChat(replies))

        self.assertEqual([highlight.text for highlight in report.highlights],
                         ["Ý đúng [1]", "Ý khác [2]"])
        self.assertEqual([highlight.sources for highlight in report.highlights], [(1,), (2,)])

    def test_document_without_chunks_is_not_sent_to_the_model(self):
        empty = ReportDocument(SOURCE_A, TITLE_A, ())
        chat = RecordingChat([""])

        report = build_report((empty,), chat)

        self.assertEqual(len(chat.sent), 1)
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
        self.assertIn("B-0803 có tiền thuê thấp hơn [2]", user_text(chat.sent[0]))

    def test_shorter_keeps_old_highlights_when_nothing_parses(self):
        report = report_fixture()

        shorter = shorten_highlights(report, RecordingChat(["không theo mẫu"]))

        self.assertEqual(shorter.highlights, report.highlights)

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

    def test_penalty_without_matching_chunks_changes_nothing(self):
        report = report_fixture()
        documents = (ReportDocument(SOURCE_A, TITLE_A, ()),)
        chat = RecordingChat([])

        updated = add_penalty_points(report, documents, chat)

        self.assertEqual(updated, report)
        self.assertEqual(chat.sent, [])


if __name__ == "__main__":
    unittest.main()
