import unittest
from unittest.mock import patch

from conversations.errors import ConversationNotFound
from conversations.models import now_text
from ingestion.store import replace_source
from tests.chat_fakes import BoundError, Search
from tests.conversation_fixtures import (
    RecordingChat,
    RecordingRetriever,
    make_api,
    make_conversation_client,
    stored_table_with_texts,
    temporary_db_path,
)
from tests.store_fakes import make_chunk, memory_table, vector_at_rank
from tests.test_ask import temporary_log_path
from tests.test_qa_log import read_lines
from ui.services.api_client import SAFE_REWRITE_ERROR
from ui.services.api_types import Exchange


class DeletingChat(RecordingChat):
    def __init__(self, replies, conversations, user_id, conversation_id):
        super().__init__(replies)
        self.conversations = conversations
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.deleted = False

    def bound_reply(self, messages):
        if not self.deleted:
            self.deleted = True
            self.conversations.service.delete_conversation(self.user_id, self.conversation_id)
        return super().bound_reply(messages)


class AskPersistenceTest(unittest.TestCase):
    def setUp(self):
        self.path = temporary_db_path()
        self.conversations = make_conversation_client(self.path)
        self.table = stored_table_with_texts()
        self.log_path = temporary_log_path()

    def test_first_question_creates_conversation_and_shares_record_id_with_qa_log(self):
        chat = RecordingChat(["Nhân viên làm tại nhà hai ngày mỗi tuần [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)

        exchange = api.ask("Làm tại nhà mấy ngày?", user_id="user-a")

        self.assertTrue(exchange.conversation_id)
        self.assertTrue(exchange.exchange_id)
        self.assertEqual(exchange.conversation_id, self.conversations.list_conversations("user-a")[0].id)
        [record] = read_lines(self.log_path)
        self.assertEqual(record["id"], exchange.record_id)
        self.assertEqual(record["channel"], "ui")
        self.assertEqual(record["answer"], exchange.answer.text)
        loaded = self.conversations.load_conversation("user-a", exchange.conversation_id)
        self.assertEqual(loaded.conversation.title, "Làm tại nhà mấy ngày?")
        [stored] = loaded.exchanges
        self.assertEqual(stored.exchange_id, exchange.exchange_id)
        self.assertEqual(stored.record_id, exchange.record_id)
        self.assertEqual(stored.question, "Làm tại nhà mấy ngày?")
        self.assertEqual(stored.answer, exchange.answer)

    def test_follow_up_uses_search_query_retrieves_answers_and_appends(self):
        chat = RecordingChat([
            "Nhân viên làm tại nhà hai ngày mỗi tuần [1].",
            Search("Điều khoản phạt trong hợp đồng thuê nhà là gì?"),
            "Điều khoản phạt là 5 triệu đồng mỗi ngày [2].",
        ])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)

        first = api.ask("Làm tại nhà mấy ngày?", user_id="user-a")
        second = api.ask("Còn điều khoản phạt thì sao?", user_id="user-a",
                         conversation_id=first.conversation_id)

        self.assertEqual(retriever.queries, [
            "Làm tại nhà mấy ngày?",
            "Điều khoản phạt trong hợp đồng thuê nhà là gì?",
        ])
        self.assertEqual(len(chat.plain_sent), 2)
        self.assertEqual(second.conversation_id, first.conversation_id)
        self.assertEqual(second.rewritten_question, "Điều khoản phạt trong hợp đồng thuê nhà là gì?")
        loaded = self.conversations.load_conversation("user-a", first.conversation_id)
        self.assertEqual([exchange.question for exchange in loaded.exchanges],
                         ["Làm tại nhà mấy ngày?", "Còn điều khoản phạt thì sao?"])
        self.assertEqual(loaded.exchanges[1].rewritten_question,
                         "Điều khoản phạt trong hợp đồng thuê nhà là gì?")
        self.assertEqual(len(read_lines(self.log_path)), 2)
        reopened = self.reopen()
        self.assertEqual(len(reopened.load_conversation("user-a", first.conversation_id).exchanges), 2)

    def reopen(self):
        return make_conversation_client(self.path)

    def test_ask_without_user_id_keeps_old_behaviour_and_writes_no_database(self):
        api = make_api(self.table, RecordingChat(["Hai ngày [1]."]), self.conversations, log_path=self.log_path)

        exchange = api.ask("Hỏi gì?")

        self.assertEqual(exchange.answer.text, "Hai ngày [1].")
        self.assertEqual(exchange.conversation_id, "")
        self.assertEqual(self.conversations.list_conversations("user-a"), ())
        self.assertEqual(len(read_lines(self.log_path)), 1)

    def test_new_conversation_does_not_delete_previous_one(self):
        chat = RecordingChat(["Trả lời một [1].", "Trả lời hai [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)

        first = api.ask("Câu một", user_id="user-a")
        second = api.ask("Câu hai", user_id="user-a")

        self.assertNotEqual(first.conversation_id, second.conversation_id)
        self.assertEqual(len(self.conversations.list_conversations("user-a")), 2)
        self.assertEqual(len(self.conversations.load_conversation("user-a", first.conversation_id).exchanges), 1)

    def test_history_comes_only_from_the_selected_conversation(self):
        chat = RecordingChat([
            "Đáp A [1].",
            "Đáp B [1].",
            "Tiếp B [2].",
        ])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        first = api.ask("Câu A", user_id="user-a")
        second = api.ask("Câu B", user_id="user-a")

        api.ask("Hỏi tiếp B", user_id="user-a", conversation_id=second.conversation_id)

        follow_up_prompt = chat.bound_sent[2][1]["content"]
        self.assertIn("Câu B", follow_up_prompt)
        self.assertIn("Đáp B [1].", follow_up_prompt)
        self.assertNotIn("Câu A", follow_up_prompt)
        self.assertNotIn("Đáp A [1].", follow_up_prompt)
        self.assertEqual(len(self.conversations.load_conversation("user-a", first.conversation_id).exchanges), 1)

    def test_follow_up_model_failure_shows_service_message_and_persists_error_exchange(self):
        chat = RecordingChat(["Đáp đầu [1].", BoundError(ConnectionError("refused"))])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Câu đầu", user_id="user-a")
        queries_after_first = list(retriever.queries)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR") as logs:
            exchange = api.ask("Câu tiếp", user_id="user-a", conversation_id=first.conversation_id)

        self.assertIsNone(exchange.answer)
        self.assertEqual(exchange.error, "Không kết nối được Ollama.")
        self.assertEqual(exchange.notice, "")
        self.assertEqual(exchange.conversation_id, first.conversation_id)
        self.assertEqual(retriever.queries, queries_after_first)
        self.assertEqual(len(chat.bound_sent), 2)
        self.assertEqual(len(chat.plain_sent), 1)
        self.assertTrue(any("Answering failed" in line for line in logs.output))
        records = read_lines(self.log_path)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[1]["error"], "Không kết nối được Ollama.")
        self.assertEqual(records[1]["id"], exchange.record_id)
        loaded = self.conversations.load_conversation("user-a", first.conversation_id)
        self.assertEqual(len(loaded.exchanges), 2)
        error_exchange = loaded.exchanges[1]
        self.assertEqual(error_exchange.exchange_id, exchange.exchange_id)
        self.assertEqual(error_exchange.error, "Không kết nối được Ollama.")
        self.assertIsNone(error_exchange.answer)

    def test_second_model_call_error_is_persisted_with_service_message(self):
        chat = RecordingChat(["Đáp đầu [1].", ConnectionError("refused")])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Câu đầu", user_id="user-a")
        queries = list(retriever.queries)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            exchange = api.ask("Câu tiếp", user_id="user-a", conversation_id=first.conversation_id)

        self.assertIsNone(exchange.answer)
        self.assertEqual(exchange.error, "Không kết nối được Ollama.")
        self.assertEqual(retriever.queries, queries + ["Câu tiếp"])
        loaded = self.conversations.load_conversation("user-a", first.conversation_id)
        self.assertEqual(loaded.exchanges[1].error, "Không kết nối được Ollama.")

    def test_history_read_failure_stops_before_retrieval_and_answer(self):
        chat = RecordingChat(["Đáp đầu [1]."])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Câu đầu", user_id="user-a")
        sent_before = list(chat.sent)
        queries_before = list(retriever.queries)

        with patch.object(self.conversations, "history_exchanges", side_effect=RuntimeError("history boom")):
            with self.assertLogs("ui.services.exchange_flow", level="ERROR") as logs:
                failed = api.ask("Câu tiếp", user_id="user-a", conversation_id=first.conversation_id)

        self.assertIsNone(failed.answer)
        self.assertEqual(SAFE_REWRITE_ERROR, "Đã có lỗi xảy ra, vui lòng thử lại sau.")
        self.assertEqual(failed.error, SAFE_REWRITE_ERROR)
        self.assertEqual(failed.error, "Đã có lỗi xảy ra, vui lòng thử lại sau.")
        self.assertEqual(failed.notice, "")
        self.assertEqual(chat.sent, sent_before)
        self.assertEqual(retriever.queries, queries_before)
        self.assertTrue(any("history boom" in line for line in logs.output))
        records = read_lines(self.log_path)
        self.assertEqual(records[-1]["error"], SAFE_REWRITE_ERROR)
        loaded = self.conversations.load_conversation("user-a", first.conversation_id).exchanges
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[1].error, SAFE_REWRITE_ERROR)

    def test_unsaved_exchange_from_failed_save_is_used_by_follow_up_prompt(self):
        from conversations.store import ConversationStore
        with ConversationStore(self.path).connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_question BEFORE INSERT ON exchanges "
                "WHEN NEW.question = 'Câu 1' "
                "BEGIN SELECT RAISE(ABORT, 'save failed'); END")
        chat = RecordingChat(["Đáp 1 [1].", "Đáp 2 [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            first = api.ask("Câu 1", user_id="user-a")
        second = api.ask("Câu 2", user_id="user-a", conversation_id="", unsaved=(first,))

        self.assertEqual(first.exchange_id, "")
        self.assertEqual(second.answer.text, "Đáp 2 [1].")
        follow_up_prompt = chat.bound_sent[1][1]["content"]
        self.assertIn("Câu 1", follow_up_prompt)
        self.assertIn("Đáp 1 [1].", follow_up_prompt)
        self.assertIn("Câu 2", follow_up_prompt)

    def test_error_and_notice_transients_are_not_sent_as_history(self):
        chat = RecordingChat(["Đáp [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        error_exchange = Exchange(question="Câu lỗi cũ", record_id="r-error", error="lỗi kỹ thuật",
                                  created_at=now_text())
        notice_exchange = Exchange(question="Câu notice cũ", record_id="r-notice", notice="Thông báo",
                                   created_at=now_text())

        api.ask("Câu mới", user_id="user-a", conversation_id="",
                unsaved=(error_exchange, notice_exchange))

        self.assertEqual(len(chat.bound_sent), 1)
        self.assertEqual(len(chat.plain_sent), 1)
        for messages in chat.sent:
            self.assertEqual(messages[1]["content"], "Câu hỏi: Câu mới")

    def test_conversation_deleted_while_answering_saves_answer_in_new_conversation(self):
        first_api = make_api(self.table, RecordingChat(["Đáp đầu [1]."]), self.conversations,
                             log_path=self.log_path)
        first = first_api.ask("Câu đầu", user_id="user-a")
        deleting_chat = DeletingChat(
            ["Đáp mới [1]."], self.conversations, "user-a", first.conversation_id)
        api = make_api(self.table, deleting_chat, self.conversations, log_path=self.log_path)

        with self.assertLogs("ui.services.exchange_flow", level="INFO") as logs:
            follow_up = api.ask("Câu tiếp", user_id="user-a", conversation_id=first.conversation_id)

        self.assertNotEqual(follow_up.conversation_id, first.conversation_id)
        self.assertTrue(follow_up.exchange_id)
        self.assertEqual(follow_up.answer.text, "Đáp mới [1].")
        self.assertIn("deleted while answering", "\n".join(logs.output))
        active = self.conversations.list_conversations("user-a")
        self.assertEqual([conversation.id for conversation in active], [follow_up.conversation_id])
        with self.conversations.service.store.connection() as connection:
            old_row = connection.execute(
                "SELECT deleted_at FROM conversations WHERE id = ?", (first.conversation_id,)).fetchone()
        self.assertIsNotNone(old_row["deleted_at"])
        loaded = self.conversations.load_conversation("user-a", follow_up.conversation_id).exchanges
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].answer.text, "Đáp mới [1].")

    def test_sqlite_save_failure_returns_answer_logs_and_keeps_qa_log(self):
        chat = RecordingChat(["Hai ngày mỗi tuần [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        from conversations.store import ConversationStore
        with ConversationStore(self.path).connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_exchanges BEFORE INSERT ON exchanges "
                "BEGIN SELECT RAISE(ABORT, 'exchange insert failed'); END")

        with self.assertLogs("ui.services.exchange_flow", level="ERROR") as logs:
            exchange = api.ask("Làm tại nhà mấy ngày?", user_id="user-a")

        self.assertEqual(exchange.answer.text, "Hai ngày mỗi tuần [1].")
        self.assertEqual(exchange.error, "")
        self.assertEqual(exchange.notice, "")
        self.assertTrue(any("exchange insert failed" in line or "Saving exchange" in line for line in logs.output))
        self.assertEqual(self.conversations.list_conversations("user-a"), ())
        [record] = read_lines(self.log_path)
        self.assertEqual(record["type"], "answer")
        self.assertEqual(record["id"], exchange.record_id)
        self.assertEqual(record["answer"], "Hai ngày mỗi tuần [1].")

    def test_sqlite_save_failure_keeps_existing_conversation_selected(self):
        chat = RecordingChat(["Đáp một [1].", "Đáp hai [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        first = api.ask("Câu một", user_id="user-a")
        from conversations.store import ConversationStore
        with ConversationStore(self.path).connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_exchanges BEFORE INSERT ON exchanges "
                "BEGIN SELECT RAISE(ABORT, 'exchange insert failed'); END")

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            exchange = api.ask("Câu hai", user_id="user-a", conversation_id=first.conversation_id)

        self.assertEqual(exchange.answer.text, "Đáp hai [1].")
        self.assertEqual(exchange.conversation_id, first.conversation_id)
        self.assertEqual(len(read_lines(self.log_path)), 2)


class SummaryPersistenceTest(unittest.TestCase):
    def setUp(self):
        self.path = temporary_db_path()
        self.conversations = make_conversation_client(self.path)
        self.log_path = temporary_log_path()
        self.table = memory_table()
        from tests.test_document_summary import CHUNKS
        replace_source(self.table, list(CHUNKS), [vector_at_rank(index) for index in range(len(CHUNKS))])

    def test_summary_without_conversation_creates_one_and_matches_qa_record(self):
        chat = RecordingChat(["Nội dung chính [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)

        exchange = api.summarize("data/a.pdf", user_id="user-a")

        self.assertEqual(exchange.question, "Tóm tắt tài liệu “Tiêu đề”")
        self.assertTrue(exchange.conversation_id)
        self.assertEqual(exchange.answer.text, "Nội dung chính [1].")
        [record] = read_lines(self.log_path)
        self.assertEqual(record["id"], exchange.record_id)
        self.assertEqual(record["question"], exchange.question)
        self.assertEqual(record["channel"], "ui")
        loaded = self.conversations.load_conversation("user-a", exchange.conversation_id)
        self.assertEqual(loaded.conversation.title, "Tóm tắt tài liệu “Tiêu đề”")
        self.assertEqual(loaded.exchanges[0].answer.text, "Nội dung chính [1].")
        self.assertEqual(loaded.exchanges[0].record_id, exchange.record_id)
        self.assertEqual(len(loaded.exchanges[0].answer.citations), 1)

    def test_summary_appends_to_selected_conversation(self):
        answers = RecordingChat(["Đáp [1].", "Tóm tắt [1]."])
        api = make_api(self.table, answers, self.conversations, log_path=self.log_path)
        first = api.ask("Hỏi gì?", user_id="user-a")

        summary = api.summarize("data/a.pdf", user_id="user-a", conversation_id=first.conversation_id)

        self.assertEqual(summary.conversation_id, first.conversation_id)
        loaded = self.conversations.load_conversation("user-a", first.conversation_id)
        self.assertEqual([exchange.question for exchange in loaded.exchanges],
                         ["Hỏi gì?", "Tóm tắt tài liệu “Tiêu đề”"])

    def test_empty_document_summary_notice_is_persisted(self):
        empty_table = memory_table()
        chat = RecordingChat([])
        api = make_api(empty_table, chat, self.conversations, log_path=self.log_path)

        exchange = api.summarize("data/missing.pdf", user_id="user-a")

        self.assertTrue(exchange.notice)
        loaded = self.conversations.load_conversation("user-a", exchange.conversation_id)
        self.assertEqual(loaded.exchanges[0].notice, exchange.notice)
        self.assertEqual(loaded.exchanges[0].status, "notice")

    def test_summary_with_other_accounts_conversation_creates_new_for_requesting_user(self):
        chat = RecordingChat(["Đáp B [1].", "Tóm tắt của A [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        other = api.ask("Câu của B", user_id="user-b")
        other_before = self.conversations.load_conversation("user-b", other.conversation_id)

        summary = api.summarize("data/a.pdf", user_id="user-a", conversation_id=other.conversation_id)

        self.assertNotEqual(summary.conversation_id, other.conversation_id)
        self.assertEqual(summary.answer.text, "Tóm tắt của A [1].")
        self.assertEqual([conversation.id for conversation in self.conversations.list_conversations("user-a")],
                         [summary.conversation_id])
        other_after = self.conversations.load_conversation("user-b", other.conversation_id)
        self.assertEqual(other_after, other_before)
        self.assertEqual(len(other_after.exchanges), 1)
        self.assertEqual(other_after.exchanges[0].question, "Câu của B")

    def test_summary_failure_is_persisted_with_error(self):
        chat = RecordingChat([ConnectionError("refused")])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)

        exchange = api.summarize("data/a.pdf", user_id="user-a")

        self.assertIsNone(exchange.answer)
        self.assertTrue(exchange.error)
        loaded = self.conversations.load_conversation("user-a", exchange.conversation_id)
        self.assertEqual(loaded.exchanges[0].error, exchange.error)
        self.assertEqual(loaded.exchanges[0].status, "error")


class AccountWrapperTest(unittest.TestCase):
    def test_conversation_methods_are_scoped_to_the_selected_user(self):
        conversations = make_conversation_client(temporary_db_path())
        self.assertEqual([user.user_id for user in conversations.demo_users()], ["user-a", "user-b"])
        table = stored_table_with_texts()
        api = make_api(table, RecordingChat(["Đáp [1]."]), conversations)
        exchange = api.ask("Câu hỏi", user_id="user-a")
        conversation_id = exchange.conversation_id

        self.assertEqual(api.list_conversations("user-b"), ())
        with self.assertRaises(ConversationNotFound):
            api.load_conversation("user-b", conversation_id)
        self.assertEqual(api.search_conversations("user-b", "Câu hỏi"), ())
        renamed = api.rename_conversation("user-a", conversation_id, "Tên mới")
        self.assertEqual(renamed.title, "Tên mới")
        self.assertEqual([item.id for item in api.search_conversations("user-a", "Tên mới")], [conversation_id])
        api.delete_conversation("user-a", conversation_id)
        self.assertEqual(api.list_conversations("user-a"), ())

    def test_bad_history_exchanges_are_not_sent_to_follow_up_prompt(self):
        conversations = make_conversation_client(temporary_db_path())
        table = stored_table_with_texts()
        chat = RecordingChat([
            "Trả lời một [1].",
            BoundError(ConnectionError("refused")),
            "Trả lời ba [1].",
        ])
        api = make_api(table, chat, conversations, log_path=temporary_log_path())
        first = api.ask("Câu hỏi một", user_id="user-a")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            failed = api.ask("Câu hỏi lỗi", user_id="user-a", conversation_id=first.conversation_id)

        api.ask("Câu hỏi ba", user_id="user-a", conversation_id=first.conversation_id)

        follow_up_prompt = chat.bound_sent[2][1]["content"]
        self.assertIn("Câu hỏi một", follow_up_prompt)
        self.assertIn("Trả lời một [1].", follow_up_prompt)
        self.assertNotIn("Câu hỏi lỗi", follow_up_prompt)
        self.assertNotIn(failed.error, follow_up_prompt)
        self.assertEqual(failed.status, "error")

    def test_snapshot_does_not_change_when_source_is_reindexed(self):
        conversations = make_conversation_client(temporary_db_path())
        table = stored_table_with_texts()
        api = make_api(table, RecordingChat(["Bản cũ [1]."]), conversations)
        exchange = api.ask("Hỏi gì?", user_id="user-a")
        loaded_before = conversations.load_conversation("user-a", exchange.conversation_id).exchanges[0]
        new_chunk = make_chunk(0, "Nội dung mới sau khi nạp lại.")
        replace_source(table, [new_chunk], [vector_at_rank(0)])

        loaded_after = conversations.load_conversation("user-a", exchange.conversation_id).exchanges[0]

        self.assertEqual(loaded_after.answer, loaded_before.answer)
        self.assertEqual(loaded_after.answer.chunks[0].text, "Nhân viên làm việc tại nhà hai ngày mỗi tuần.")


class RatingSoftDeleteTest(unittest.TestCase):
    def test_qa_log_and_rating_survive_soft_delete(self):
        conversations = make_conversation_client(temporary_db_path())
        table = stored_table_with_texts()
        log_path = temporary_log_path()
        api = make_api(table, RecordingChat(["Đáp [1]."]), conversations, log_path=log_path)
        exchange = api.ask("Hỏi gì?", user_id="user-a")
        api.rate(exchange.record_id, "up", user_id="user-a")
        before = read_lines(log_path)

        api.delete_conversation("user-a", exchange.conversation_id)

        self.assertEqual(read_lines(log_path), before)
        self.assertEqual([record["type"] for record in before], ["answer", "rating"])
        self.assertTrue(before[1]["rating"] == "up")


if __name__ == "__main__":
    unittest.main()
