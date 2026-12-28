import dataclasses
import tempfile
import time
import unicodedata
import unittest
from pathlib import Path

from conversations.errors import (
    ConversationNotFound,
    InvalidTitleError,
    UnknownUserError,
)
from conversations.models import (
    STATUS_ANSWERED,
    STATUS_ERROR,
    STATUS_NOTICE,
    TITLE_MAX_CHARS,
    ExchangeDraft,
)
from conversations.service import ConversationService
from conversations.settings import DemoUser
from conversations.store import ConversationStore
from generation.answer import Answer
from generation.prompt import NOT_FOUND
from ingestion.models import Chunk

USERS = (DemoUser("user-a", "Người A"), DemoUser("user-b", "Người B"))


def temporary_db():
    return Path(tempfile.mkdtemp()) / "conversations.sqlite3"


def new_service(path=None):
    return ConversationService(ConversationStore(path or temporary_db()), USERS)


def make_chunk(index=0, text="Nội dung đoạn.", **overrides):
    chunk = Chunk(
        chunk_id=f"data/a.pdf#{index}",
        source="data/a.pdf",
        title="Hợp đồng thuê",
        heading_path=("Điều 1", "Phạt"),
        text=text,
        pages=(1, 2),
        element_kinds=("paragraph",),
    )
    return dataclasses.replace(chunk, **overrides) if overrides else chunk


def make_answer(text="Câu trả lời [1].", chunks=None, citations=None, **overrides):
    if chunks is None:
        chunks = (make_chunk(),)
    if citations is None:
        citations = ((1, chunks[0]),)
    values = {"text": text, "citations": citations, "cited": True, "not_found": False, "chunks": chunks}
    values.update(overrides)
    return Answer(**values)


def answer_draft(question, answer=None, **overrides):
    if answer is None:
        answer = make_answer()
    values = {"question": question, "record_id": f"record-{question}", "answer": answer}
    values.update(overrides)
    return ExchangeDraft(**values)


class ConversationCrudTest(unittest.TestCase):
    def setUp(self):
        self.path = temporary_db()
        self.service = new_service(self.path)

    def test_no_conversation_exists_until_first_exchange(self):
        self.assertEqual(self.service.list_conversations("user-a"), ())

        result = self.service.append_exchange("user-a", None, answer_draft("Hợp đồng có phạt bao nhiêu?"))

        self.assertEqual(result.conversation.title, "Hợp đồng có phạt bao nhiêu?")
        self.assertEqual(result.exchange.question, "Hợp đồng có phạt bao nhiêu?")
        self.assertEqual(len(self.service.list_conversations("user-a")), 1)

    def test_auto_title_is_collapsed_and_truncated(self):
        question = "   Điều   khoản  phạt   " + "rất dài " * 30

        result = self.service.append_exchange("user-a", None, answer_draft(question))

        title = result.conversation.title
        self.assertLessEqual(len(title), TITLE_MAX_CHARS)
        self.assertTrue(title.startswith("Điều khoản phạt rất dài"))
        self.assertTrue(title.endswith("…"))
        self.assertNotIn("\n", title)

    def test_follow_up_appends_without_changing_title(self):
        first = self.service.append_exchange("user-a", None, answer_draft("Câu hỏi đầu"))
        self.service.append_exchange("user-a", first.conversation.id, answer_draft("Câu hỏi sau"))

        detail = self.service.load_conversation("user-a", first.conversation.id)

        self.assertEqual(detail.conversation.title, "Câu hỏi đầu")
        self.assertEqual([exchange.question for exchange in detail.exchanges], ["Câu hỏi đầu", "Câu hỏi sau"])
        self.assertEqual([exchange.position for exchange in detail.exchanges], [0, 1])
        self.assertGreaterEqual(detail.conversation.updated_at, first.conversation.updated_at)

    def test_list_is_newest_updated_first_and_per_user(self):
        first = self.service.append_exchange("user-a", None, answer_draft("Hội thoại một"))
        time.sleep(0.01)
        self.service.append_exchange("user-a", None, answer_draft("Hội thoại hai"))
        self.service.append_exchange("user-b", None, answer_draft("Hội thoại một"))

        listed = self.service.list_conversations("user-a")

        self.assertEqual([conversation.title for conversation in listed], ["Hội thoại hai", "Hội thoại một"])
        self.assertEqual(len(self.service.list_conversations("user-b")), 1)
        time.sleep(0.01)
        self.service.append_exchange("user-a", first.conversation.id, answer_draft("Hỏi tiếp"))
        listed_again = self.service.list_conversations("user-a")
        self.assertEqual([conversation.title for conversation in listed_again],
                         ["Hội thoại một", "Hội thoại hai"])

    def test_rename_validates_and_keeps_content(self):
        result = self.service.append_exchange("user-a", None, answer_draft("Câu hỏi"))
        before = self.service.load_conversation("user-a", result.conversation.id)

        renamed = self.service.rename_conversation("user-a", result.conversation.id, "  Tên mới  ")

        self.assertEqual(renamed.title, "Tên mới")
        after = self.service.load_conversation("user-a", result.conversation.id)
        self.assertEqual(after.conversation.title, "Tên mới")
        self.assertEqual(after.exchanges, before.exchanges)
        with self.assertRaises(InvalidTitleError):
            self.service.rename_conversation("user-a", result.conversation.id, "   ")
        with self.assertRaises(InvalidTitleError):
            self.service.rename_conversation("user-a", result.conversation.id, "x" * (TITLE_MAX_CHARS + 1))

    def test_soft_delete_hides_but_keeps_rows(self):
        result = self.service.append_exchange("user-a", None, answer_draft("Câu hỏi tìm kiếm"))
        conversation_id = result.conversation.id

        self.service.delete_conversation("user-a", conversation_id)

        self.assertEqual(self.service.list_conversations("user-a"), ())
        self.assertEqual(self.service.search_conversations("user-a", "tìm kiếm"), ())
        with self.assertRaises(ConversationNotFound):
            self.service.load_conversation("user-a", conversation_id)
        with self.assertRaises(ConversationNotFound):
            self.service.delete_conversation("user-a", conversation_id)
        with ConversationStore(self.path).connection() as connection:
            conversation = connection.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
            exchange_count = connection.execute(
                "SELECT COUNT(*) FROM exchanges WHERE conversation_id = ?", (conversation_id,)).fetchone()[0]
            chunk_count = connection.execute(
                "SELECT COUNT(*) FROM exchange_chunks WHERE exchange_id = ?", (result.exchange.id,)).fetchone()[0]
        self.assertIsNotNone(conversation["deleted_at"])
        self.assertEqual(exchange_count, 1)
        self.assertEqual(chunk_count, 1)

    def test_wrong_account_cannot_read_rename_delete_or_search(self):
        result = self.service.append_exchange("user-a", None, answer_draft("Nội dung riêng của A"))

        self.assertEqual(self.service.list_conversations("user-b"), ())
        self.assertEqual(self.service.search_conversations("user-b", "riêng"), ())
        with self.assertRaises(ConversationNotFound):
            self.service.load_conversation("user-b", result.conversation.id)
        with self.assertRaises(ConversationNotFound):
            self.service.rename_conversation("user-b", result.conversation.id, "Chiếm")
        with self.assertRaises(ConversationNotFound):
            self.service.delete_conversation("user-b", result.conversation.id)
        self.service.append_exchange("user-b", None, answer_draft("Nội dung riêng của A"))
        self.assertEqual(len(self.service.list_conversations("user-b")), 1)
        self.assertEqual(self.service.load_conversation("user-a", result.conversation.id).conversation.title,
                         "Nội dung riêng của A")

    def test_search_finds_vietnamese_title_question_and_answer_ignoring_case(self):
        answer_chunk = make_chunk(text="Mức phạt là 5 triệu đồng mỗi ngày.")
        answer = make_answer("Mức phạt 5 triệu [1].", (answer_chunk,))
        result = self.service.append_exchange(
            "user-a", None, answer_draft("Điều khoản phạt là gì?", answer))
        self.service.rename_conversation("user-a", result.conversation.id, "Hợp đồng thuê căn A-1205")

        self.assertEqual([c.id for c in self.service.search_conversations("user-a", "HỢP ĐỒNG")],
                         [result.conversation.id])
        self.assertEqual([c.id for c in self.service.search_conversations("user-a", "điều khoản phạt")],
                         [result.conversation.id])
        self.assertEqual([c.id for c in self.service.search_conversations("user-a", "5 TRIỆU")],
                         [result.conversation.id])
        self.assertEqual(self.service.search_conversations("user-a", "không có ở đây"), ())
        self.assertEqual(len(self.service.search_conversations("user-a", "   ")), 1)

    def test_search_normalizes_vietnamese_nfc_and_nfd_in_both_directions(self):
        nfc = "Hợp đồng thuê căn hộ, điều khoản phạt"
        answer_chunk = make_chunk(text="Mức phạt là năm triệu đồng.")
        answer = make_answer("Mức phạt là năm triệu đồng [1].", (answer_chunk,))
        stored_nfc = self.service.append_exchange("user-a", None, answer_draft(nfc, answer))
        self.service.rename_conversation("user-a", stored_nfc.conversation.id, "Hợp đồng thuê căn hộ")
        nfd_question = unicodedata.normalize("NFD", "Điều khoản phạt là gì?")
        nfd_answer_chunk = make_chunk(1, unicodedata.normalize("NFD", "Mức phạt là năm triệu đồng."))
        nfd_answer = make_answer(
            unicodedata.normalize("NFD", "Mức phạt là năm triệu đồng [1]."), (nfd_answer_chunk,))
        stored_nfd = self.service.append_exchange(
            "user-a", None, answer_draft(nfd_question, nfd_answer))
        self.service.rename_conversation("user-a", stored_nfd.conversation.id,
                                         unicodedata.normalize("NFD", "Hợp đồng thuê căn hộ"))

        for query in (
            unicodedata.normalize("NFD", "Hợp đồng thuê căn hộ"),
            unicodedata.normalize("NFD", "Điều khoản phạt"),
            unicodedata.normalize("NFD", "Mức phạt là năm triệu đồng"),
        ):
            with self.subTest(direction="nfc stored, nfd query", query=query):
                self.assertEqual(
                    {conversation.id for conversation in self.service.search_conversations("user-a", query)},
                    {stored_nfc.conversation.id, stored_nfd.conversation.id},
                )
        for query in ("Hợp đồng thuê căn hộ", "Điều khoản phạt", "Mức phạt là năm triệu đồng"):
            with self.subTest(direction="nfd stored, nfc query", query=query):
                self.assertEqual(
                    {conversation.id for conversation in self.service.search_conversations("user-a", query)},
                    {stored_nfc.conversation.id, stored_nfd.conversation.id},
                )
        self.assertEqual(
            len(self.service.search_conversations("user-a", " \u00a0\t ")), 2)

    def test_unknown_user_is_rejected(self):
        with self.assertRaises(UnknownUserError):
            self.service.list_conversations("missing")
        with self.assertRaises(UnknownUserError):
            self.service.append_exchange("missing", None, answer_draft("Hỏi"))


class ExchangeSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.path = temporary_db()
        self.service = new_service(self.path)

    def test_answer_round_trip_keeps_every_chunk_and_citation_number_and_order(self):
        first = make_chunk(0, "Đoạn một.", pages=(1,), heading_path=("Chương 1",))
        second = make_chunk(1, "Đoạn hai.", pages=(2, 3), element_kinds=("table",),
                            table_id="data/a.pdf#table-1", table_part=0)
        third = make_chunk(2, "Đoạn ba không được trích.", pages=(4,))
        answer = make_answer(
            text="Hai [2] rồi một [1].",
            chunks=(first, second, third),
            citations=((2, second), (1, first)),
            rewritten_question="Điều khoản phạt trong hợp đồng A-1205 là gì?",
        )
        result = self.service.append_exchange(
            "user-a", None, answer_draft("Còn phạt thì sao?", answer, record_id="qa-123"))
        reopened = new_service(self.path)

        detail = reopened.load_conversation("user-a", result.conversation.id)
        [loaded] = detail.exchanges

        self.assertEqual(loaded.question, "Còn phạt thì sao?")
        self.assertEqual(loaded.rewritten_question, "Điều khoản phạt trong hợp đồng A-1205 là gì?")
        self.assertEqual(loaded.record_id, "qa-123")
        self.assertEqual(loaded.status, STATUS_ANSWERED)
        self.assertEqual(loaded.answer, answer)
        self.assertEqual([snapshot.chunk for snapshot in loaded.chunks], [first, second, third])
        self.assertEqual([snapshot.position for snapshot in loaded.chunks], [0, 1, 2])
        self.assertEqual([snapshot.citation_number for snapshot in loaded.chunks], [1, 2, None])
        self.assertEqual([snapshot.citation_order for snapshot in loaded.chunks], [1, 0, None])
        self.assertIsNone(loaded.rating)
        self.assertEqual(loaded.error, "")
        self.assertEqual(loaded.notice, "")

    def test_table_chunks_round_trip_separately_from_retrieved_answer_chunks(self):
        retrieved = make_chunk(0, "Đoạn văn được tìm thấy.", title="Tài liệu")
        cited_table = make_chunk(
            1, "| Mục | Số |\n|---|---|\n| A | 1 |", element_kinds=("table",),
            table_id="data/a.pdf#table-1", table_part=0)
        other_table_part = make_chunk(
            2, "| Mục | Số |\n|---|---|\n| B | 2 |", element_kinds=("table",),
            table_id="data/a.pdf#table-1", table_part=1)
        answer = make_answer("Đáp [1].", (retrieved, cited_table), ((1, cited_table),))
        chunk_table = make_chunk(
            3, "| Mục | Số |\n|---|---|\n| C | 3 |", element_kinds=("table",),
            table_id="data/a.pdf#table-2", table_part=0)
        draft = ExchangeDraft(
            question="Vẽ biểu đồ", record_id="r1", answer=answer,
            table_chunks=(cited_table, other_table_part, chunk_table))

        result = self.service.append_exchange("user-a", None, draft)
        loaded = self.service.load_conversation("user-a", result.conversation.id).exchanges[0]

        self.assertEqual(loaded.answer, answer)
        self.assertEqual(loaded.answer.chunks, (retrieved, cited_table))
        self.assertEqual(loaded.table_chunks, (cited_table, other_table_part, chunk_table))
        self.assertEqual([snapshot.chunk for snapshot in loaded.chunks], [retrieved, cited_table])

    def test_not_found_answer_round_trips(self):
        chunk = make_chunk(0, "Đoạn liên quan.")
        answer = Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=(chunk,))

        result = self.service.append_exchange("user-a", None, answer_draft("Không có?", answer))

        loaded = self.service.load_conversation("user-a", result.conversation.id).exchanges[0]
        self.assertTrue(loaded.answer.not_found)
        self.assertTrue(loaded.answer.cited)
        self.assertEqual(loaded.answer.text, NOT_FOUND)
        self.assertEqual(loaded.answer.chunks, (chunk,))
        self.assertEqual(loaded.chunks[0].citation_number, None)

    def test_error_and_notice_exchanges_round_trip(self):
        error_result = self.service.append_exchange(
            "user-a", None, ExchangeDraft(question="Lỗi", record_id="r1", error="Không kết nối được Ollama."))
        self.service.append_exchange(
            "user-a", error_result.conversation.id,
            ExchangeDraft(question="Tóm tắt", record_id="r2", notice="Tài liệu này chưa có nội dung để tóm tắt."))

        exchanges = self.service.load_conversation("user-a", error_result.conversation.id).exchanges

        self.assertIsNone(exchanges[0].answer)
        self.assertEqual(exchanges[0].status, STATUS_ERROR)
        self.assertEqual(exchanges[0].error, "Không kết nối được Ollama.")
        self.assertEqual(exchanges[0].chunks, ())
        self.assertIsNone(exchanges[1].answer)
        self.assertEqual(exchanges[1].status, STATUS_NOTICE)
        self.assertEqual(exchanges[1].notice, "Tài liệu này chưa có nội dung để tóm tắt.")

    def test_invalid_exchange_without_outcome_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.append_exchange("user-a", None, ExchangeDraft(question="Không có gì"))

    def test_snapshot_survives_source_disappearing_and_reopening(self):
        chunk = make_chunk(0, "Nội dung gốc trong snapshot.", title="Tiêu đề cũ", pages=(3,))
        result = self.service.append_exchange(
            "user-a", None, answer_draft("Hỏi", make_answer("Trả lời [1].", (chunk,))))
        reopened = new_service(self.path)

        loaded = reopened.load_conversation("user-a", result.conversation.id).exchanges[0]

        self.assertEqual(loaded.answer.chunks[0].text, "Nội dung gốc trong snapshot.")
        self.assertEqual(loaded.answer.chunks[0].title, "Tiêu đề cũ")
        self.assertEqual(loaded.answer.chunks[0].pages, (3,))


if __name__ == "__main__":
    unittest.main()
