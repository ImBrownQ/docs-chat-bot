"""Conversation restore UI: snapshots, sources, rating persistence and errors."""
import dataclasses
import tempfile
import unittest
from pathlib import Path

from conversations.models import ExchangeDraft
from conversations.service import ConversationService
from conversations.store import ConversationStore
from ingestion.store import replace_source
from tests.chat_fakes import DirectReply
from tests.conversation_fixtures import make_api
from tests.conversation_ui_helpers import (
    USERS,
    FixedRetriever,
    all_ui_text,
    ask,
    assistant_replies,
    build_env,
    drop_rating_trigger,
    fail_rating_update,
    open_chat_app,
    reopen_api,
    select_conversation,
)
from tests.store_fakes import make_chunk, memory_table, vector_at_rank
from tests.test_qa_log import read_lines
from ui.components.answer import DIRECT_REPLY_NOTE, NO_CITATION_WARNING
from ui.components.sources import DOWNLOAD_BUTTON, FILE_MISSING_NOTE, FULL_TEXT_BUTTON
from ui.config import SERVICE_ERROR
from ui.services.api_client import SAFE_REWRITE_ERROR
from ui.services.api_types import (
    RatingRejectedError,
)


class SnapshotRestoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.original = self.folder / "nguon_cu.pdf"
        self.original.write_bytes(b"ORIGINAL FILE BYTES")
        old_chunk = dataclasses.replace(
            make_chunk(0, "Nội dung snapshot bản cũ bất biến."),
            chunk_id=f"{self.original}#0", source=str(self.original), title="Tên tài liệu lúc hỏi",
            heading_path=("Điều khoản cũ",), pages=(3,),
        )
        self.env = build_env(chunks=[old_chunk], replies=["Đáp án dựa trên snapshot [1]."])
        self.old_chunk = old_chunk
        self.exchange = self.env.api.ask("Hỏi về điều khoản", user_id="user-a")

    def test_snapshot_sources_ignore_reindexed_document_and_missing_qdrant(self):
        self.env.conversations.service.rate_exchange("user-a", self.exchange.exchange_id, "up")
        new_chunk = dataclasses.replace(self.old_chunk, title="Tiêu đề mới sau nạp lại", text="NỘI DUNG MỚI KHÁC HẲN")
        replace_source(self.env.table, [new_chunk], [vector_at_rank(0)])

        api = reopen_api(self.env)
        app = open_chat_app(api)
        select_conversation(app, self.exchange.conversation_id)

        self.assertEqual(app.exception, [])
        reply = assistant_replies(app)[0]
        markdown_values = [element.value for element in reply.markdown]
        self.assertIn("Đáp án dựa trên snapshot [1].", markdown_values)
        labels = [value for value in markdown_values if value.startswith("**[1]")]
        self.assertTrue(labels)
        self.assertIn("Tên tài liệu lúc hỏi", labels[0])
        self.assertIn("Điều khoản cũ", labels[0])
        chat_text = " ".join(element.value for message in app.chat_message for element in message.markdown)
        self.assertNotIn("Tiêu đề mới sau nạp lại", chat_text)
        self.assertNotIn("NỘI DUNG MỚI KHÁC HẲN", chat_text)

        [full_button] = [b for b in reply.button if b.label == FULL_TEXT_BUTTON]
        full_button.click().run()
        self.assertIn("Nội dung snapshot bản cũ bất biến.", [element.value for element in app.text])
        dialog_text = " ".join(element.value for element in list(app.caption) + list(app.markdown))
        self.assertIn(self.original.name, dialog_text)

        self.original.unlink()
        empty_api = reopen_api(self.env, table=memory_table())
        reopened = open_chat_app(empty_api)
        select_conversation(reopened, self.exchange.conversation_id)
        self.assertEqual(reopened.exception, [])
        self.assertIn("Nội dung snapshot bản cũ bất biến.", " ".join(
            element.value for element in reopened.caption))
        self.assertIn(FILE_MISSING_NOTE, [c.value for c in reopened.caption])
        download_buttons = [b for b in reopened.button if b.label == DOWNLOAD_BUTTON]
        self.assertEqual(len(download_buttons), 1)
        self.assertTrue(download_buttons[0].disabled)
        self.assertEqual(reopened.button(key=f"rate-up-{self.exchange.record_id}").proto.type, "primary")

    def test_download_uses_current_file_only_and_recovers_when_restored(self):
        app = open_chat_app(reopen_api(self.env))
        select_conversation(app, self.exchange.conversation_id)

        self.assertEqual(len([d for d in app.get("download_button") if d.label == DOWNLOAD_BUTTON]), 1)

        self.original.unlink()
        app.run()
        self.assertEqual([d for d in app.get("download_button") if d.label == DOWNLOAD_BUTTON], [])
        self.assertIn("Nội dung snapshot bản cũ bất biến.", " ".join(c.value for c in app.caption))

        self.original.write_bytes(b"RESTORED FILE")
        app.run()
        self.assertEqual(len([d for d in app.get("download_button") if d.label == DOWNLOAD_BUTTON]), 1)

    def test_rating_click_passes_ids_persists_and_rerenders_persisted_state(self):
        calls = []
        base = self.env.api

        class SpyApi:
            def __getattr__(self, name):
                return getattr(base, name)

            def rate(self, record_id, rating, user_id="", exchange_id=""):
                calls.append((record_id, rating, user_id, exchange_id))
                return base.rate(record_id, rating, user_id=user_id, exchange_id=exchange_id)

        app = open_chat_app(SpyApi())
        select_conversation(app, self.exchange.conversation_id)
        app.button(key=f"rate-up-{self.exchange.record_id}").click().run()

        self.assertEqual(calls[-1], (self.exchange.record_id, "up", "user-a", self.exchange.exchange_id))
        self.assertEqual(app.exception, [])

        app.button(key=f"rate-down-{self.exchange.record_id}").click().run()
        loaded = self.env.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertEqual(loaded.rating, "down")
        self.assertEqual(app.button(key=f"rate-down-{self.exchange.record_id}").proto.type, "primary")
        self.assertEqual(app.button(key=f"rate-up-{self.exchange.record_id}").proto.type, "secondary")

        ratings = [r for r in read_lines(self.env.log_path) if r["type"] == "rating"]
        self.assertEqual([r["rating"] for r in ratings], ["up", "down"])
        self.assertTrue(all(r["id"] == self.exchange.record_id for r in ratings))

        self.env.api.rate(self.exchange.record_id, "up", user_id="user-a", exchange_id=self.exchange.exchange_id)
        app.run()
        self.assertEqual(app.button(key=f"rate-up-{self.exchange.record_id}").proto.type, "primary")
        self.assertEqual(app.button(key=f"rate-down-{self.exchange.record_id}").proto.type, "secondary")

    def test_restores_notice_technical_error_and_safe_rewrite_error_without_leaking_details(self):
        service = ConversationService(ConversationStore(self.env.db_path), USERS)
        first = service.append_exchange(
            "user-a", None, ExchangeDraft(question="Câu notice", notice="Thông báo bảo trì."))
        cid = first.conversation.id
        service.append_exchange("user-a", cid, ExchangeDraft(
            question="Câu lỗi kỹ thuật", error="sqlite3.OperationalError: database is locked"))
        service.append_exchange("user-a", cid, ExchangeDraft(
            question="Câu lỗi rewrite", error=SAFE_REWRITE_ERROR, rewritten_question="rewritten secret query"))

        app = open_chat_app(reopen_api(self.env))
        select_conversation(app, cid)

        self.assertEqual(app.exception, [])
        errors = [element.value for element in app.error]
        self.assertIn(SERVICE_ERROR, errors)
        self.assertIn(SAFE_REWRITE_ERROR, errors)
        self.assertIn("Thông báo bảo trì.", [element.value for element in app.info])
        text = all_ui_text(app)
        self.assertNotIn("sqlite3", text)
        self.assertNotIn("database is locked", text)
        self.assertNotIn("rewritten secret query", text)
        self.assertEqual([b for b in app.button if b.label in ("Hữu ích", "Chưa đúng")], [])


    def test_direct_reply_line_survives_reopening_the_conversation(self):
        env = build_env(replies=[DirectReply("Chào bạn!")])
        exchange = env.api.ask("Chào bạn", user_id="user-a")
        self.assertEqual(exchange.answer.chunks, ())

        app = open_chat_app(reopen_api(env))
        select_conversation(app, exchange.conversation_id)

        self.assertEqual(app.exception, [])
        reply = assistant_replies(app)[0]
        self.assertIn("Chào bạn!", [markdown.value for markdown in reply.markdown])
        self.assertIn(DIRECT_REPLY_NOTE, [caption.value for caption in reply.caption])
        self.assertEqual(DIRECT_REPLY_NOTE, "Trả lời trực tiếp, không tra cứu tài liệu.")
        self.assertEqual([warning.value for warning in reply.warning], [])
        self.assertNotIn(NO_CITATION_WARNING, [caption.value for caption in reply.caption])

    def test_duplicate_library_titles_stay_disambiguated_for_a_cited_snapshot(self):
        source_a = "data/hop_dong_a.pdf"
        source_b = "data/hop_dong_b.pdf"
        chunk_a = dataclasses.replace(
            make_chunk(0, "Nội dung hợp đồng A."),
            chunk_id=f"{source_a}#0", source=source_a, title="Hợp đồng thuê",
        )
        chunk_b = dataclasses.replace(
            make_chunk(1, "Nội dung hợp đồng B."),
            chunk_id=f"{source_b}#0", source=source_b, title="Hợp đồng thuê",
        )
        env = build_env(chunks=[chunk_a, chunk_b], replies=["Đáp [1]."])
        api = make_api(env.table, env.chat, env.conversations, retriever=FixedRetriever([chunk_a]),
                       log_path=env.log_path)
        app = open_chat_app(api)

        ask(app, "Hợp đồng A nói gì?")

        self.assertEqual(app.exception, [])
        reply = assistant_replies(app)[0]
        labels = [element.value for element in reply.markdown if element.value.startswith("**[1]")]
        self.assertTrue(labels)
        self.assertIn("hop dong a", labels[0])
        self.assertNotIn("Hợp đồng thuê", labels[0])


class RatingPersistenceUiTest(unittest.TestCase):
    def setUp(self):
        self.env = build_env(replies=["Đáp [1]."])
        self.exchange = self.env.api.ask("Hỏi gì?", user_id="user-a")
        self.app = open_chat_app(self.env.api)
        select_conversation(self.app, self.exchange.conversation_id)

    def test_failed_rating_keeps_clicked_button_and_logs_one_rating_then_later_save_clears_override(self):
        fail_rating_update(self.env.db_path, "down")
        record_id = self.exchange.record_id

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            self.app.button(key=f"rate-down-{record_id}").click().run()

        self.assertEqual(self.app.exception, [])
        self.assertEqual(self.app.button(key=f"rate-down-{record_id}").proto.type, "primary")
        self.assertEqual(self.app.button(key=f"rate-up-{record_id}").proto.type, "secondary")
        self.assertEqual(self.app.session_state["rating-value-" + record_id], "down")
        ratings = [record for record in read_lines(self.env.log_path) if record["type"] == "rating"]
        self.assertEqual([(record["id"], record["rating"]) for record in ratings], [(record_id, "down")])
        stored = self.env.conversations.load_conversation(
            "user-a", self.exchange.conversation_id).exchanges[0]
        self.assertIsNone(stored.rating)

        drop_rating_trigger(self.env.db_path)
        self.app.button(key=f"rate-down-{record_id}").click().run()

        self.assertEqual(self.app.exception, [])
        self.assertNotIn("rating-value-" + record_id, self.app.session_state)
        self.assertEqual(self.app.button(key=f"rate-down-{record_id}").proto.type, "primary")
        stored = self.env.conversations.load_conversation(
            "user-a", self.exchange.conversation_id).exchanges[0]
        self.assertEqual(stored.rating, "down")

    def test_rejected_rating_keeps_buttons_unlit_and_writes_no_rating_log(self):
        base = self.env.api

        class RejectingApi:
            def __getattr__(self, name):
                return getattr(base, name)

            def rate(self, *args, **kwargs):
                raise RatingRejectedError("not allowed")

        app = open_chat_app(RejectingApi())
        select_conversation(app, self.exchange.conversation_id)

        app.button(key=f"rate-up-{self.exchange.record_id}").click().run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.button(key=f"rate-up-{self.exchange.record_id}").proto.type, "secondary")
        self.assertEqual(app.button(key=f"rate-down-{self.exchange.record_id}").proto.type, "secondary")
        self.assertNotIn("rating-value-" + self.exchange.record_id, app.session_state)
        self.assertEqual([record for record in read_lines(self.env.log_path) if record["type"] == "rating"], [])


if __name__ == "__main__":
    unittest.main()
