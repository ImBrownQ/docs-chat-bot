import unittest
from unittest.mock import patch

from conversations.errors import ConversationNotFound
from conversations.models import now_text
from generation.rewrite import REWRITE_SYSTEM_PROMPT
from generation.routing import ATTITUDE_SYSTEM_PROMPT, HELP_SYSTEM_PROMPT, NEGATIVE_REPLY, UNCLEAR_REACTION_REPLY
from ingestion.store import replace_source
from tests.chat_fakes import route_reply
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
from tests.test_generation_rewrite import RecordingChat as ScriptedChat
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

    def invoke(self, messages):
        routed = route_reply(messages)
        if routed is not None:
            return routed
        if not self.deleted:
            self.deleted = True
            self.conversations.service.delete_conversation(self.user_id, self.conversation_id)
        return super().invoke(messages)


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

    def test_follow_up_rewrites_retrieves_answers_and_appends(self):
        chat = RecordingChat([
            "Nhân viên làm tại nhà hai ngày mỗi tuần [1].",
            "Điều khoản phạt trong hợp đồng thuê nhà là gì?",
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
        self.assertEqual(len(chat.sent), 3)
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
            "Câu B độc lập?",
            "Tiếp B [2].",
        ])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        first = api.ask("Câu A", user_id="user-a")
        second = api.ask("Câu B", user_id="user-a")

        api.ask("Hỏi tiếp B", user_id="user-a", conversation_id=second.conversation_id)

        rewrite_prompt = chat.sent[2][1]["content"]
        self.assertIn("Câu B", rewrite_prompt)
        self.assertIn("Đáp B [1].", rewrite_prompt)
        self.assertNotIn("Câu A", rewrite_prompt)
        self.assertNotIn("Đáp A [1].", rewrite_prompt)
        self.assertEqual(len(self.conversations.load_conversation("user-a", first.conversation_id).exchanges), 1)

    def test_rewrite_failure_logs_technical_error_returns_safe_message_and_persists_error_exchange(self):
        chat = RecordingChat(["Đáp đầu [1].", "   "])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Câu đầu", user_id="user-a")
        queries_after_first = list(retriever.queries)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR") as logs:
            exchange = api.ask("Câu tiếp", user_id="user-a", conversation_id=first.conversation_id)

        self.assertIsNone(exchange.answer)
        self.assertEqual(exchange.error, SAFE_REWRITE_ERROR)
        self.assertEqual(exchange.notice, "")
        self.assertEqual(exchange.conversation_id, first.conversation_id)
        self.assertEqual(retriever.queries, queries_after_first)
        self.assertEqual(len(chat.sent), 2)
        self.assertTrue(any("RewriteError" in line or "viết lại" in line for line in logs.output))
        records = read_lines(self.log_path)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[1]["error"], SAFE_REWRITE_ERROR)
        self.assertEqual(records[1]["id"], exchange.record_id)
        loaded = self.conversations.load_conversation("user-a", first.conversation_id)
        self.assertEqual(len(loaded.exchanges), 2)
        error_exchange = loaded.exchanges[1]
        self.assertEqual(error_exchange.exchange_id, exchange.exchange_id)
        self.assertEqual(error_exchange.error, SAFE_REWRITE_ERROR)
        self.assertIsNone(error_exchange.answer)

    def test_rewrite_llm_error_also_prevents_retrieval_and_is_persisted(self):
        chat = RecordingChat(["Đáp đầu [1].", ConnectionError("refused")])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Câu đầu", user_id="user-a")
        queries = list(retriever.queries)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            exchange = api.ask("Câu tiếp", user_id="user-a", conversation_id=first.conversation_id)

        self.assertIsNone(exchange.answer)
        self.assertEqual(exchange.error, SAFE_REWRITE_ERROR)
        self.assertEqual(retriever.queries, queries)
        loaded = self.conversations.load_conversation("user-a", first.conversation_id)
        self.assertEqual(loaded.exchanges[1].error, SAFE_REWRITE_ERROR)

    def test_history_read_failure_stops_before_rewrite_retrieval_and_answer(self):
        chat = RecordingChat(["Đáp đầu [1].", "Câu viết lại?", "Đáp hai [1]."])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Câu đầu", user_id="user-a")
        sent_before = list(chat.sent)
        queries_before = list(retriever.queries)

        with patch.object(self.conversations, "history_exchanges", side_effect=RuntimeError("history boom")):
            with self.assertLogs("ui.services.exchange_flow", level="ERROR") as logs:
                failed = api.ask("Câu tiếp", user_id="user-a", conversation_id=first.conversation_id)

        self.assertIsNone(failed.answer)
        self.assertEqual(failed.error, SAFE_REWRITE_ERROR)
        self.assertEqual(failed.notice, "")
        self.assertEqual(chat.sent, sent_before)
        self.assertEqual(retriever.queries, queries_before)
        self.assertTrue(any("history boom" in line for line in logs.output))
        records = read_lines(self.log_path)
        self.assertEqual(records[-1]["error"], SAFE_REWRITE_ERROR)
        loaded = self.conversations.load_conversation("user-a", first.conversation_id).exchanges
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[1].error, SAFE_REWRITE_ERROR)

    def test_unsaved_exchange_from_failed_save_is_used_by_follow_up_rewrite(self):
        from conversations.store import ConversationStore
        with ConversationStore(self.path).connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_question BEFORE INSERT ON exchanges "
                "WHEN NEW.question = 'Câu 1' "
                "BEGIN SELECT RAISE(ABORT, 'save failed'); END")
        chat = RecordingChat(["Đáp 1 [1].", "Câu 2 độc lập?", "Đáp 2 [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            first = api.ask("Câu 1", user_id="user-a")
        second = api.ask("Câu 2", user_id="user-a", conversation_id="", unsaved=(first,))

        self.assertEqual(first.exchange_id, "")
        self.assertEqual(second.answer.text, "Đáp 2 [1].")
        rewrite_prompt = next(
            messages[1]["content"] for messages in chat.sent
            if "Lịch sử hội thoại" in messages[1]["content"]
        )
        self.assertIn("Câu 1", rewrite_prompt)
        self.assertIn("Đáp 1 [1].", rewrite_prompt)
        self.assertIn("Câu 2", rewrite_prompt)

    def test_error_and_notice_transients_are_not_sent_as_history(self):
        chat = RecordingChat(["Đáp [1]."])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        error_exchange = Exchange(question="Câu lỗi cũ", record_id="r-error", error="lỗi kỹ thuật",
                                  created_at=now_text())
        notice_exchange = Exchange(question="Câu notice cũ", record_id="r-notice", notice="Thông báo",
                                   created_at=now_text())

        api.ask("Câu mới", user_id="user-a", conversation_id="",
                unsaved=(error_exchange, notice_exchange))

        self.assertEqual(len(chat.sent), 1)
        prompt = chat.sent[0][1]["content"]
        self.assertNotIn("Câu lỗi cũ", prompt)
        self.assertNotIn("Câu notice cũ", prompt)
        self.assertNotIn("Lịch sử hội thoại", prompt)

    def test_conversation_deleted_while_answering_saves_answer_in_new_conversation(self):
        first_api = make_api(self.table, RecordingChat(["Đáp đầu [1]."]), self.conversations,
                             log_path=self.log_path)
        first = first_api.ask("Câu đầu", user_id="user-a")
        deleting_chat = DeletingChat(
            ["Câu viết lại?", "Đáp mới [1]."], self.conversations, "user-a", first.conversation_id)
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
        chat = RecordingChat(["Đáp một [1].", "Câu hai độc lập?", "Đáp hai [1]."])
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


class SmallTalkHistoryTest(unittest.TestCase):
    def setUp(self):
        self.path = temporary_db_path()
        self.conversations = make_conversation_client(self.path)
        self.table = stored_table_with_texts()
        self.log_path = temporary_log_path()

    def test_hello_then_document_question_does_not_rewrite(self):
        chat = ScriptedChat([
            "SOCIAL", "NEUTRAL", "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu.",
            "ASK", "Nhân viên làm tại nhà hai ngày mỗi tuần [1].", "Trả lời dự phòng [1].",
        ])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, chat, self.conversations, retriever=retriever, log_path=self.log_path)

        hello = api.ask("hi", user_id="user-a")
        follow_up = api.ask("Làm tại nhà mấy ngày?", user_id="user-a", conversation_id=hello.conversation_id)

        self.assertEqual(hello.answer.text, "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu.")
        self.assertEqual(retriever.queries, ["Làm tại nhà mấy ngày?"])
        self.assertEqual(follow_up.rewritten_question, "")
        self.assertNotIn(REWRITE_SYSTEM_PROMPT, [messages[0]["content"] for messages in chat.sent])
        self.assertEqual(len(chat.sent), 5)
        self.assertNotIn("Ngữ cảnh hội thoại", chat.sent[4][1]["content"])

    def test_thanks_between_questions_is_dropped_after_reading_history_from_sqlite(self):
        first_chat = ScriptedChat([
            "ASK", "Nhân viên làm tại nhà hai ngày mỗi tuần [1].",
            "SOCIAL", "SOCIAL", "POSITIVE", "Không có gì!",
        ])
        api = make_api(self.table, first_chat, self.conversations, log_path=self.log_path)
        first = api.ask("Làm tại nhà mấy ngày?", user_id="user-a")
        thanks = api.ask("cảm ơn", user_id="user-a", conversation_id=first.conversation_id)

        reopened = make_conversation_client(self.path)
        follow_chat = ScriptedChat(["ASK", "Làm tại nhà mấy ngày?", "Hai ngày mỗi tuần [1]."])
        follow_api = make_api(self.table, follow_chat, reopened, log_path=self.log_path)
        follow_up = follow_api.ask("Còn điều kiện gì?", user_id="user-a", conversation_id=first.conversation_id)

        self.assertTrue(thanks.answer.is_small_talk)
        self.assertEqual(len(first_chat.sent), 6)
        self.assertIn("Lượt trước", first_chat.sent[2][1]["content"])
        self.assertEqual(first_chat.sent[3][1]["content"], "Tin nhắn mới nhất: cảm ơn")
        self.assertEqual(follow_up.rewritten_question, "Làm tại nhà mấy ngày?")
        rewrite_messages = [messages for messages in follow_chat.sent
                            if messages[0]["content"] == REWRITE_SYSTEM_PROMPT]
        self.assertEqual(len(rewrite_messages), 1)
        prompt = rewrite_messages[0][1]["content"]
        self.assertIn("Làm tại nhà mấy ngày?", prompt)
        self.assertIn("Nhân viên làm tại nhà hai ngày mỗi tuần [1].", prompt)
        self.assertNotIn("cảm ơn", prompt)
        self.assertNotIn("Không có gì!", prompt)
        loaded = reopened.load_conversation("user-a", first.conversation_id)
        self.assertEqual([exchange.question for exchange in loaded.exchanges],
                         ["Làm tại nhà mấy ngày?", "cảm ơn", "Còn điều kiện gì?"])

    def test_unclear_reaction_is_left_out_of_memory_after_reloading_sqlite(self):
        first_chat = ScriptedChat([
            "ASK", "Nhân viên làm tại nhà hai ngày mỗi tuần [1].",
            "REACT", "NEUTRAL", "NO",
        ])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, first_chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Làm tại nhà mấy ngày?", user_id="user-a")
        reaction = api.ask("bot như cc", user_id="user-a", conversation_id=first.conversation_id)

        self.assertEqual(reaction.answer.text, UNCLEAR_REACTION_REPLY)
        self.assertTrue(reaction.answer.is_small_talk)
        self.assertEqual(reaction.rewritten_question, "")
        self.assertEqual(retriever.queries, ["Làm tại nhà mấy ngày?"])
        self.assertEqual(len(first_chat.sent), 5)
        self.assertEqual(first_chat.sent[3][0]["content"], ATTITUDE_SYSTEM_PROMPT)
        self.assertEqual(first_chat.sent[3][1]["content"],
                         "Lượt trước\nNgười dùng: Làm tại nhà mấy ngày?\n"
                         "Chatbot: Nhân viên làm tại nhà hai ngày mỗi tuần [1].\n\n"
                         "Tin nhắn mới nhất: bot như cc")
        self.assertEqual(first_chat.sent[4][0]["content"], HELP_SYSTEM_PROMPT)

        reopened = make_conversation_client(self.path)
        follow_chat = ScriptedChat(["ASK", "Làm tại nhà mấy ngày?", "Hai ngày mỗi tuần [1]."])
        follow_retriever = RecordingRetriever(self.table)
        follow_api = make_api(self.table, follow_chat, reopened, retriever=follow_retriever,
                              log_path=self.log_path)
        follow_up = follow_api.ask("Còn điều kiện gì?", user_id="user-a", conversation_id=first.conversation_id)

        self.assertEqual(follow_up.rewritten_question, "Làm tại nhà mấy ngày?")
        rewrite_messages = [messages for messages in follow_chat.sent
                            if messages[0]["content"] == REWRITE_SYSTEM_PROMPT]
        self.assertEqual(len(rewrite_messages), 1)
        prompt = rewrite_messages[0][1]["content"]
        self.assertIn("Làm tại nhà mấy ngày?", prompt)
        self.assertIn("Nhân viên làm tại nhà hai ngày mỗi tuần [1].", prompt)
        self.assertNotIn("bot như cc", prompt)
        self.assertNotIn(UNCLEAR_REACTION_REPLY, prompt)
        loaded = reopened.load_conversation("user-a", first.conversation_id)
        self.assertEqual([exchange.question for exchange in loaded.exchanges],
                         ["Làm tại nhà mấy ngày?", "bot như cc", "Còn điều kiện gì?"])
        self.assertEqual(loaded.exchanges[1].answer.text, UNCLEAR_REACTION_REPLY)

    def test_reaction_after_document_question_is_not_searched_or_rewritten_and_follow_up_uses_document_question(self):
        first_chat = ScriptedChat([
            "ASK", "Nhân viên làm tại nhà hai ngày mỗi tuần [1].",
            "REACT", "NEGATIVE",
        ])
        retriever = RecordingRetriever(self.table)
        api = make_api(self.table, first_chat, self.conversations, retriever=retriever, log_path=self.log_path)
        first = api.ask("Làm tại nhà mấy ngày?", user_id="user-a")
        reaction = api.ask("sai bét", user_id="user-a", conversation_id=first.conversation_id)

        self.assertEqual(retriever.queries, ["Làm tại nhà mấy ngày?"])
        self.assertEqual(reaction.rewritten_question, "")
        self.assertTrue(reaction.answer.is_small_talk)
        self.assertEqual(reaction.answer.text, NEGATIVE_REPLY)
        self.assertEqual(len(first_chat.sent), 4)
        self.assertIn("Nhân viên làm tại nhà hai ngày mỗi tuần [1].", first_chat.sent[2][1]["content"])
        self.assertIn("Nhân viên làm tại nhà hai ngày mỗi tuần [1].", first_chat.sent[3][1]["content"])

        reopened = make_conversation_client(self.path)
        follow_chat = ScriptedChat(["ASK", "Điều kiện làm việc tại nhà là gì?", "Hai ngày mỗi tuần [1]."])
        follow_retriever = RecordingRetriever(self.table)
        follow_api = make_api(self.table, follow_chat, reopened, retriever=follow_retriever,
                              log_path=self.log_path)
        follow_up = follow_api.ask("Còn điều kiện gì?", user_id="user-a", conversation_id=first.conversation_id)

        self.assertEqual(reaction.conversation_id, follow_up.conversation_id)
        self.assertEqual(retriever.queries, ["Làm tại nhà mấy ngày?"])
        self.assertEqual(follow_retriever.queries, ["Điều kiện làm việc tại nhà là gì?"])
        self.assertEqual(follow_up.rewritten_question, "Điều kiện làm việc tại nhà là gì?")
        rewrite_messages = [messages for messages in follow_chat.sent
                            if messages[0]["content"] == REWRITE_SYSTEM_PROMPT]
        self.assertEqual(len(rewrite_messages), 1)
        prompt = rewrite_messages[0][1]["content"]
        self.assertIn("Làm tại nhà mấy ngày?", prompt)
        self.assertIn("Nhân viên làm tại nhà hai ngày mỗi tuần [1].", prompt)
        self.assertNotIn("sai bét", prompt)
        self.assertNotIn(NEGATIVE_REPLY, prompt)
        loaded = reopened.load_conversation("user-a", first.conversation_id)
        self.assertEqual([exchange.question for exchange in loaded.exchanges],
                         ["Làm tại nhà mấy ngày?", "sai bét", "Còn điều kiện gì?"])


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

    def test_summary_answer_stays_in_history_for_follow_up_rewrite(self):
        chat = RecordingChat([
            "Đáp mở đầu [1].", "Nội dung chính [1].", "Câu hỏi độc lập?", "Trả lời sau [1].",
        ])
        api = make_api(self.table, chat, self.conversations, log_path=self.log_path)
        first = api.ask("Hỏi gì?", user_id="user-a")
        summary = api.summarize("data/a.pdf", user_id="user-a", conversation_id=first.conversation_id)

        api.ask("Còn gì nữa?", user_id="user-a", conversation_id=first.conversation_id)

        self.assertFalse(summary.answer.is_small_talk)
        rewrite_prompt = chat.sent[2][1]["content"]
        self.assertIn("Tóm tắt tài liệu", rewrite_prompt)
        self.assertIn("Nội dung chính [1].", rewrite_prompt)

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

    def test_bad_history_exchanges_are_not_sent_to_follow_up_rewrite(self):
        conversations = make_conversation_client(temporary_db_path())
        table = stored_table_with_texts()
        chat = RecordingChat([
            "Trả lời một [1].",
            "   ",
            "Câu hỏi độc lập?",
            "Trả lời ba [1].",
        ])
        api = make_api(table, chat, conversations, log_path=temporary_log_path())
        first = api.ask("Câu hỏi một", user_id="user-a")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            failed = api.ask("Câu hỏi lỗi", user_id="user-a", conversation_id=first.conversation_id)

        api.ask("Câu hỏi ba", user_id="user-a", conversation_id=first.conversation_id)

        rewrite_prompt = chat.sent[2][1]["content"]
        self.assertIn("Câu hỏi một", rewrite_prompt)
        self.assertIn("Trả lời một [1].", rewrite_prompt)
        self.assertNotIn("Câu hỏi lỗi", rewrite_prompt)
        self.assertNotIn(failed.error, rewrite_prompt)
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
