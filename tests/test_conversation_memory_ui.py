"""Conversation memory and failure UI: unsaved order, interrupted runs, deleted conversations and summaries."""
import unittest

from streamlit.testing.v1 import AppTest

from generation.answer import Answer
from tests.conversation_fixtures import RecordingChat, RecordingRetriever, make_api
from tests.conversation_ui_helpers import (
    CONVERSATION_KEY,
    HERO_INPUT_KEY,
    ORPHAN_NOTICE,
    STILL_ANSWERING_TEXT,
    USER_KEY,
    USER_SELECT_KEY,
    WAITING_KEY,
    all_ui_text,
    app_navigation_harness,
    ask,
    build_env,
    chat_page,
    chat_page_with_answered_item,
    chat_page_with_detached_box,
    chat_page_with_waiting,
    fail_exchange_inserts,
    fail_question_inserts,
    library_page,
    library_page_counting_navigation,
    library_page_with_answered_item,
    library_page_with_stale_upload_flag,
    library_page_with_waiting,
    library_summary_page,
    open_chat_app,
    page_no_users_summary_order,
    page_waiting_handle_cleanup,
    page_watcher_with_state,
    page_watcher_with_upload_dialog,
    page_with_growing_answered_box,
    page_with_raising_ask,
    reopen_api,
    select_conversation,
    submit_hero,
    user_questions,
)
from ui.components.conversations import NEW_CHAT_KEY
from ui.services.api_client import SAFE_REWRITE_ERROR
from ui.services.api_types import (
    Exchange,
)
from ui.state.session import ANSWERED_KEY, AnsweredExchange


class InterruptedRunAnswerTest(unittest.TestCase):
    def unsaved_item(self, record_id="rec-transient", conversation_id=""):
        answer = Answer(text="Đáp tạm [1].", citations=(), cited=False, not_found=False, chunks=())
        exchange = Exchange(
            question="Câu chưa lưu", record_id=record_id, answer=answer, conversation_id=conversation_id)
        return AnsweredExchange(exchange, conversation_id, 0)

    def test_saved_item_in_box_is_shown_selected_and_box_is_removed(self):
        env = build_env(replies=["Đáp đã lưu [1]."])
        saved = env.api.ask("Câu đã lưu", user_id="user-a")
        item = AnsweredExchange(saved, "", 0)

        app = AppTest.from_function(chat_page_with_answered_item, args=(env.api, item)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["conversation_id"], saved.conversation_id)
        self.assertEqual(user_questions(app), ["Câu đã lưu"])
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_unsaved_item_in_box_is_shown_as_transient_and_box_is_removed(self):
        env = build_env()
        item = self.unsaved_item()

        app = AppTest.from_function(chat_page_with_answered_item, args=(env.api, item)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["conversation_id"], "")
        self.assertEqual(user_questions(app), ["Câu chưa lưu"])
        self.assertIn("Đáp tạm [1].", all_ui_text(app))
        self.assertEqual(app.session_state[ANSWERED_KEY], [])
        self.assertEqual([entry.record_id for entry in app.session_state["transient_exchanges"]], ["rec-transient"])

    def test_old_generation_item_does_not_switch_back_from_current_conversation(self):
        env = build_env(replies=["Đáp A [1].", "Đáp B [1]."])
        first = env.api.ask("Câu A", user_id="user-a")
        second = env.api.ask("Câu B", user_id="user-a")
        item = AnsweredExchange(first, "", 0)

        app = AppTest.from_function(
            chat_page_with_answered_item, args=(env.api, item, second.conversation_id, 1)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["conversation_id"], second.conversation_id)
        self.assertEqual(user_questions(app), ["Câu B"])
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_detached_box_reference_after_account_switch_cannot_leak_old_answer(self):
        env = build_env(replies=["Đáp A [1]."])
        exchange = env.api.ask("Câu riêng A", user_id="user-a")

        app = AppTest.from_function(chat_page_with_detached_box, args=(env.api, exchange)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), [])
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_waiting_marker_shows_still_answering_caption(self):
        env = build_env()
        app = AppTest.from_function(chat_page_with_waiting, args=(env.api, ["wait-1"])).run()

        self.assertEqual(app.exception, [])
        self.assertIn(STILL_ANSWERING_TEXT, [caption.value for caption in app.caption])

    def test_no_waiting_marker_does_not_draw_still_answering_caption(self):
        env = build_env()
        app = AppTest.from_function(chat_page_with_waiting, args=(env.api, [])).run()

        self.assertEqual(app.exception, [])
        self.assertNotIn(STILL_ANSWERING_TEXT, all_ui_text(app))

    def test_raising_ask_clears_waiting_token(self):
        app = AppTest.from_function(page_with_raising_ask).run()

        self.assertTrue(app.exception)
        self.assertEqual(len(app.session_state["waiting_during_ask"]), 1)
        self.assertEqual(app.session_state.get(WAITING_KEY, []), [])

    def test_new_item_added_while_settling_remains_in_box(self):
        old_item = self.unsaved_item("rec-old")
        new_item = self.unsaved_item("rec-new")

        app = AppTest.from_function(page_with_growing_answered_box, args=(old_item, new_item)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["remaining_box_records"], ["rec-new"])
        self.assertEqual(app.session_state["remaining_transient_records"], ["rec-old"])


class PendingQuestionDiscardTest(unittest.TestCase):
    def test_store_error_discards_pending_question(self):
        import dataclasses

        from tests.store_fakes import unreachable_store
        from ui.state.session import PENDING_KEY

        env = build_env()
        api = dataclasses.replace(env.api, table=unreachable_store()[0])
        app = AppTest.from_function(chat_page, args=(api,))
        app.session_state[PENDING_KEY] = "Câu chờ"
        app = app.run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state.get(PENDING_KEY))
        self.assertEqual(env.chat.sent, [])

    def test_empty_store_discards_pending_question(self):
        import dataclasses

        from tests.store_fakes import memory_table
        from ui.state.session import PENDING_KEY

        env = build_env()
        api = dataclasses.replace(env.api, table=memory_table())
        app = AppTest.from_function(chat_page, args=(api,))
        app.session_state[PENDING_KEY] = "Câu chờ"
        app = app.run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state.get(PENDING_KEY))
        self.assertEqual(env.chat.sent, [])


class WaitingHandleTest(unittest.TestCase):
    def test_end_waiting_cleans_captured_containers_without_reading_session_state(self):
        app = AppTest.from_function(page_waiting_handle_cleanup).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["old_waiting"], [])
        self.assertEqual(app.session_state["old_starting"], {})
        self.assertEqual(app.session_state["new_waiting"], [])
        self.assertEqual(app.session_state["new_starting"], {})


class LibraryInterruptedAnswerTest(unittest.TestCase):
    def unsaved_item(self, record_id="rec-library-transient", from_library=False):
        answer = Answer(text="Đáp tạm thư viện [1].", citations=(), cited=False, not_found=False, chunks=())
        exchange = Exchange(question="Câu chưa lưu", record_id=record_id, answer=answer)
        return AnsweredExchange(exchange, "", 0, from_library=from_library)

    def test_library_summary_item_in_box_is_settled_and_opens_chat(self):
        env = build_env(replies=["Tóm tắt [1]."])
        summary = env.api.summarize(env.chunks[0].source, user_id="user-a")
        item = AnsweredExchange(summary, "", 0, from_library=True)

        app = AppTest.from_function(library_page_with_answered_item, args=(env.api, item)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["action"], ("chat",))
        self.assertEqual(app.session_state[CONVERSATION_KEY], summary.conversation_id)
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_chat_answer_in_box_on_library_does_not_switch_page(self):
        env = build_env(replies=["Đáp chat [1]."])
        saved = env.api.ask("Câu chat", user_id="user-a")
        item = AnsweredExchange(saved, "", 0)

        app = AppTest.from_function(library_page_with_answered_item, args=(env.api, item)).run()

        self.assertEqual(app.exception, [])
        self.assertNotIn("action", app.session_state)
        self.assertEqual(app.session_state[CONVERSATION_KEY], saved.conversation_id)
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_chat_answer_after_switching_conversation_stays_on_library(self):
        env = build_env(replies=["Đáp A [1].", "Đáp B [1]."])
        first = env.api.ask("Câu A", user_id="user-a")
        second = env.api.ask("Câu B", user_id="user-a")
        item = AnsweredExchange(first, "", 0)

        app = AppTest.from_function(
            library_page_with_answered_item,
            args=(env.api, item, second.conversation_id, 1)).run()

        self.assertEqual(app.exception, [])
        self.assertNotIn("action", app.session_state)
        self.assertEqual(app.session_state[CONVERSATION_KEY], second.conversation_id)
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_old_generation_library_summary_does_not_open_chat(self):
        env = build_env(replies=["Đáp A [1].", "Tóm tắt cũ [1]."])
        first = env.api.ask("Câu A", user_id="user-a")
        summary = env.api.summarize(env.chunks[0].source, user_id="user-a")
        item = AnsweredExchange(summary, first.conversation_id, 0, from_library=True)

        app = AppTest.from_function(
            library_page_with_answered_item,
            args=(env.api, item, first.conversation_id, 1)).run()

        self.assertEqual(app.exception, [])
        self.assertNotIn("action", app.session_state)
        self.assertEqual(app.session_state[CONVERSATION_KEY], first.conversation_id)
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_real_interrupted_library_summary_opens_chat_when_resumed(self):
        env = build_env(replies=["Tóm tắt bị ngắt [1]."])
        first = AppTest.from_function(
            library_summary_page, args=(env.api, env.chunks[0].source)).run()
        stopped = first.button(key="go-summary").click().run()

        self.assertEqual(stopped.exception, [])
        [item] = stopped.session_state[ANSWERED_KEY]
        self.assertTrue(item.from_library)

        resumed = AppTest.from_function(
            library_page_with_answered_item, args=(env.api, item)).run()

        self.assertEqual(resumed.exception, [])
        self.assertEqual(resumed.session_state["action"], ("chat",))
        self.assertEqual(resumed.session_state[ANSWERED_KEY], [])

    def test_unsaved_library_summary_item_becomes_transient_and_opens_chat(self):
        env = build_env()
        item = self.unsaved_item(from_library=True)

        app = AppTest.from_function(library_page_with_answered_item, args=(env.api, item)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["action"], ("chat",))
        self.assertEqual([entry.record_id for entry in app.session_state["transient_exchanges"]],
                         ["rec-library-transient"])
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_unsaved_chat_item_on_library_does_not_switch_page(self):
        env = build_env()
        item = self.unsaved_item(record_id="rec-chat-transient")

        app = AppTest.from_function(library_page_with_answered_item, args=(env.api, item)).run()

        self.assertEqual(app.exception, [])
        self.assertNotIn("action", app.session_state)
        self.assertEqual([entry.record_id for entry in app.session_state["transient_exchanges"]],
                         ["rec-chat-transient"])
        self.assertEqual(app.session_state[ANSWERED_KEY], [])

    def test_library_shows_waiting_marker_while_answer_is_pending(self):
        env = build_env()
        app = AppTest.from_function(library_page_with_waiting, args=(env.api, ["wait-1"])).run()

        self.assertEqual(app.exception, [])
        self.assertIn(STILL_ANSWERING_TEXT, [caption.value for caption in app.caption])

    def test_normal_library_summary_opens_chat_once(self):
        env = build_env(replies=["Tóm tắt bình thường [1]."])
        app = AppTest.from_function(library_page_counting_navigation, args=(env.api,)).run()
        app.checkbox(key=f"pick-{env.chunks[0].source}").check().run()
        app.button(key="library-summarize").click().run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["open_chat_calls"], 1)
        self.assertEqual(app.session_state["action"], ("chat",))


class UploadDialogWatcherTest(unittest.TestCase):
    def item(self):
        answer = Answer(text="Đáp chat [1].", citations=(), cited=False, not_found=False, chunks=())
        exchange = Exchange(question="Câu chat", record_id="rec-watcher", answer=answer)
        return AnsweredExchange(exchange, "", 0)

    def test_watcher_does_not_rerun_while_upload_dialog_is_open(self):
        app = AppTest.from_function(
            page_watcher_with_upload_dialog, args=(self.item(), True)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["watcher_reruns"], 0)

    def test_watcher_reruns_when_upload_dialog_is_closed(self):
        app = AppTest.from_function(
            page_watcher_with_upload_dialog, args=(self.item(), False)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["watcher_reruns"], 1)

    def test_watcher_reruns_when_wait_ended_without_an_answer(self):
        app = AppTest.from_function(
            page_watcher_with_state, args=(None, [], False)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["watcher_reruns"], 1)

    def test_watcher_does_not_rerun_while_still_waiting(self):
        app = AppTest.from_function(
            page_watcher_with_state, args=(None, ["wait-1"], False)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["watcher_reruns"], 0)

    def test_watcher_does_not_rerun_after_interruption_while_upload_dialog_is_open(self):
        app = AppTest.from_function(
            page_watcher_with_state, args=(None, [], True)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["watcher_reruns"], 0)

    def test_full_library_run_clears_stale_upload_dialog_flag(self):
        env = build_env()
        app = AppTest.from_function(library_page_with_stale_upload_flag, args=(env.api,)).run()

        self.assertEqual(app.exception, [])
        self.assertFalse(app.session_state.get("upload-dialog-open", False))


class NoUsersSummaryTest(unittest.TestCase):
    def test_no_users_summary_captures_history_before_calling_model(self):
        app = AppTest.from_function(page_no_users_summary_order).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["summary_calls"], ["history", "summarize", "open_chat"])
        self.assertEqual(app.session_state["summary_history_count"], 1)


class DeletedConversationQuestionTest(unittest.TestCase):
    def test_typed_question_after_remote_delete_moves_to_hero_and_is_not_asked_until_submit(self):
        env = build_env(replies=["Đáp đầu [1].", "Đáp mới [1]."])
        first = env.api.ask("Câu đầu", user_id="user-a")
        app = open_chat_app(env.api)
        select_conversation(app, first.conversation_id)
        env.api.delete_conversation("user-a", first.conversation_id)
        sent_before = list(env.chat.sent)
        queries_before = list(env.retriever.queries)

        ask(app, "Câu gõ còn giữ")

        self.assertEqual(app.exception, [])
        self.assertEqual(env.chat.sent, sent_before)
        self.assertEqual(env.retriever.queries, queries_before)
        self.assertEqual(app.text_input(key=HERO_INPUT_KEY).value, "Câu gõ còn giữ")
        self.assertIn(ORPHAN_NOTICE, [info.value for info in app.info])
        self.assertEqual(env.conversations.list_conversations("user-a"), ())
        self.assertEqual(user_questions(app), [])

        app = submit_hero(app)
        self.assertEqual(app.exception, [])
        self.assertEqual([conversation.title for conversation in env.conversations.list_conversations("user-a")],
                         ["Câu gõ còn giữ"])
        self.assertEqual(user_questions(app), ["Câu gõ còn giữ"])
        app.run()
        self.assertEqual(user_questions(app), ["Câu gõ còn giữ"])

    def test_pending_question_after_remote_delete_moves_to_hero_and_is_asked_once_after_submit(self):
        env = build_env(replies=["Đáp đầu [1].", "Đáp mới [1]."])
        first = env.api.ask("Câu đầu", user_id="user-a")
        app = open_chat_app(env.api)
        select_conversation(app, first.conversation_id)
        env.api.delete_conversation("user-a", first.conversation_id)
        sent_before = list(env.chat.sent)

        app.session_state["pending_question"] = "Câu từ nút"
        app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(env.chat.sent, sent_before)
        self.assertEqual(app.text_input(key=HERO_INPUT_KEY).value, "Câu từ nút")
        self.assertIn(ORPHAN_NOTICE, [info.value for info in app.info])
        self.assertEqual(user_questions(app), [])

        app = submit_hero(app)
        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), ["Câu từ nút"])
        app.run()
        self.assertEqual(user_questions(app), ["Câu từ nút"])
        self.assertEqual(len(env.conversations.list_conversations("user-a")), 1)

    def test_typed_question_with_remaining_transient_is_asked_once_in_normal_flow(self):
        env = build_env(replies=[
            "Đáp đầu [1].", "Câu lỗi viết lại?", "Đáp lỗi [1].", "Câu gõ mới viết lại?", "Đáp gõ mới [1].",
        ])
        first = env.api.ask("Câu đầu", user_id="user-a")
        app = open_chat_app(env.api)
        select_conversation(app, first.conversation_id)
        fail_question_inserts(env.db_path, "Câu lỗi")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu lỗi")
        env.api.delete_conversation("user-a", first.conversation_id)

        ask(app, "Câu gõ mới")

        self.assertEqual(app.exception, [])
        self.assertEqual(app.info, [])
        self.assertEqual(user_questions(app), ["Câu lỗi", "Câu gõ mới"])
        app.run()
        self.assertEqual(user_questions(app), ["Câu lỗi", "Câu gõ mới"])
        self.assertEqual(len(env.conversations.list_conversations("user-a")), 1)
        self.assertIn("Câu gõ mới", [conversation.title for conversation in
                                     env.conversations.list_conversations("user-a")])

    def test_pending_question_with_remaining_transient_is_requeued_and_asked_once(self):
        env = build_env(replies=[
            "Đáp đầu [1].", "Câu lỗi viết lại?", "Đáp lỗi [1].", "Câu gợi ý viết lại?", "Đáp gợi ý [1].",
        ])
        first = env.api.ask("Câu đầu", user_id="user-a")
        app = open_chat_app(env.api)
        select_conversation(app, first.conversation_id)
        fail_question_inserts(env.db_path, "Câu lỗi")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu lỗi")
        env.api.delete_conversation("user-a", first.conversation_id)
        app.session_state["pending_question"] = "Câu gợi ý"
        if "chat-input" in app.session_state:
            del app.session_state["chat-input"]

        app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.info, [])
        self.assertEqual(user_questions(app), ["Câu lỗi", "Câu gợi ý"])
        app.run()
        self.assertEqual(user_questions(app), ["Câu lỗi", "Câu gợi ý"])
        self.assertEqual(len(env.conversations.list_conversations("user-a")), 1)
        self.assertEqual(app.session_state["pending_question"] if "pending_question" in app.session_state else None,
                         None)


class UnsavedOrderTest(unittest.TestCase):
    def test_first_save_failure_then_saved_second_keeps_both_in_time_order(self):
        env = build_env(replies=["Đáp 1 [1].", "Câu 2 viết lại?", "Đáp 2 [1]."])
        fail_question_inserts(env.db_path, "Câu 1")
        app = open_chat_app(env.api)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu 1")
        ask(app, "Câu 2")
        app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), ["Câu 1", "Câu 2"])
        self.assertEqual(len(env.conversations.list_conversations("user-a")), 1)

    def test_middle_save_failure_keeps_123_order(self):
        env = build_env(replies=[
            "Đáp 1 [1].", "Câu 2 viết lại?", "Đáp 2 [1].", "Câu 3 viết lại?", "Đáp 3 [1].",
        ])
        fail_question_inserts(env.db_path, "Câu 2")
        app = open_chat_app(env.api)

        ask(app, "Câu 1")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu 2")
        ask(app, "Câu 3")
        app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), ["Câu 1", "Câu 2", "Câu 3"])

    def test_fourth_question_sees_stored_and_unsaved_history_in_123_order(self):
        env = build_env(replies=[
            "Đáp 1 [1].",
            "Câu 2 viết lại?", "Đáp 2 [1].",
            "Câu 3 viết lại?", "Đáp 3 [1].",
            "Câu 4 viết lại?", "Đáp 4 [1].",
        ])
        fail_question_inserts(env.db_path, "Câu 2")
        app = open_chat_app(env.api)

        ask(app, "Câu 1")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu 2")
        ask(app, "Câu 3")
        ask(app, "Câu 4")

        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), ["Câu 1", "Câu 2", "Câu 3", "Câu 4"])
        rewrite_prompts = [
            messages[1]["content"] for messages in env.chat.sent
            if "Lịch sử hội thoại" in messages[1]["content"]
        ]
        fourth_prompt = next(prompt for prompt in rewrite_prompts if "Câu 4" in prompt)
        positions = [fourth_prompt.index(question) for question in ("Câu 1", "Câu 2", "Câu 3")]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("Đáp 1 [1].", fourth_prompt)
        self.assertIn("Đáp 2 [1].", fourth_prompt)
        self.assertIn("Đáp 3 [1].", fourth_prompt)

    def test_new_chat_does_not_carry_unsaved_excharge_from_previous_start(self):
        env = build_env(replies=["Đáp lỗi [1].", "Đáp sạch [1]."])
        fail_question_inserts(env.db_path, "Câu lỗi")
        app = open_chat_app(env.api)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu lỗi")
        self.assertEqual(user_questions(app), ["Câu lỗi"])

        app.button(key=NEW_CHAT_KEY).click().run()
        self.assertEqual(user_questions(app), [])

        ask(app, "Câu sạch")
        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), ["Câu sạch"])


class MemoryAndFailureUiTest(unittest.TestCase):
    def test_follow_up_uses_history_of_selected_conversation_only_and_hides_rewritten_query(self):
        rewritten = "Làm tại nhà mấy ngày theo chính sách công ty?"
        chat = RecordingChat([
            "Đáp của hội thoại B [1].", "Đáp A [1].", rewritten, "Kết quả follow-up [1].",
        ])
        env = build_env(replies=[])
        env.chat = chat
        env.retriever = RecordingRetriever(env.table)
        env.api = make_api(env.table, chat, env.conversations, retriever=env.retriever, log_path=env.log_path)
        other = env.api.ask("Chủ đề bí mật hội thoại B", user_id="user-a")
        first = env.api.ask("Chính sách làm tại nhà", user_id="user-a", conversation_id="")
        self.assertNotEqual(other.conversation_id, first.conversation_id)

        app = open_chat_app(env.api)
        select_conversation(app, first.conversation_id)
        ask(app, "Vậy điều kiện phạt ra sao?")

        self.assertEqual(app.exception, [])
        self.assertEqual(env.retriever.queries[-1], rewritten)
        rewrite_messages = [m for m in chat.sent if "Lịch sử hội thoại" in m[1]["content"]]
        self.assertTrue(rewrite_messages)
        rewrite_prompt = rewrite_messages[-1][1]["content"]
        self.assertIn("Chính sách làm tại nhà", rewrite_prompt)
        self.assertIn("Đáp A [1].", rewrite_prompt)
        self.assertNotIn("Chủ đề bí mật hội thoại B", rewrite_prompt)
        self.assertNotIn("Đáp của hội thoại B [1].", rewrite_prompt)
        self.assertIn("Vậy điều kiện phạt ra sao?", user_questions(app))
        main_markdown = [m.value for message in app.chat_message for m in message.markdown]
        self.assertNotIn(rewritten, main_markdown)

    def test_rewrite_failure_shows_exact_safe_message_and_persists_question(self):
        env = build_env(replies=["Đáp đầu [1].", "   "])
        first = env.api.ask("Câu đầu tiên", user_id="user-a")
        queries_before = list(env.retriever.queries)
        app = open_chat_app(env.api)
        select_conversation(app, first.conversation_id)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu tiếp lỗi rewrite")

        self.assertEqual(app.exception, [])
        self.assertIn(SAFE_REWRITE_ERROR, [element.value for element in app.error])
        self.assertEqual(SAFE_REWRITE_ERROR, "Đã có lỗi xảy ra, vui lòng thử lại sau.")
        self.assertIn("Câu tiếp lỗi rewrite", user_questions(app))
        self.assertEqual(env.retriever.queries, queries_before)

        reopened = open_chat_app(reopen_api(env))
        select_conversation(reopened, first.conversation_id)
        self.assertIn(SAFE_REWRITE_ERROR, [element.value for element in reopened.error])
        self.assertIn("Câu tiếp lỗi rewrite", user_questions(reopened))

    def test_sqlite_save_failure_keeps_transient_answer_until_new_session(self):
        env = build_env(replies=["Đáp đầu [1]."])
        first = env.api.ask("Câu đầu ổn định", user_id="user-a")
        fail_exchange_inserts(env.db_path)

        app = open_chat_app(env.api)
        select_conversation(app, first.conversation_id)
        env.chat.replies.extend(["Câu hỏi viết lại độc lập?", "Đáp tạm khi DB lỗi [1]."])

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu follow-up lưu lỗi")

        self.assertEqual(app.exception, [])
        self.assertEqual(app.error, [])
        self.assertEqual(app.warning, [])
        self.assertIn("Đáp tạm khi DB lỗi [1].", all_ui_text(app))

        app.run()
        self.assertIn("Đáp tạm khi DB lỗi [1].", all_ui_text(app))
        self.assertEqual(app.error, [])

        app.button(key=NEW_CHAT_KEY).click().run()
        env.chat.replies.extend(["Đáp tạm cho hội thoại mới [1]."])
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Hội thoại mới lưu lỗi")

        self.assertEqual(app.exception, [])
        self.assertEqual(app.error, [])
        self.assertIn("Đáp tạm cho hội thoại mới [1].", all_ui_text(app))
        app.run()
        self.assertIn("Đáp tạm cho hội thoại mới [1].", all_ui_text(app))

        fresh = open_chat_app(reopen_api(env))
        select_conversation(fresh, first.conversation_id)
        self.assertNotIn("Đáp tạm khi DB lỗi [1].", all_ui_text(fresh))
        stored = env.conversations.load_conversation("user-a", first.conversation_id).exchanges
        self.assertEqual(len(stored), 1)


class SummarizeNavigationTest(unittest.TestCase):
    def test_direct_library_summary_uses_first_account_and_opens_its_conversation(self):
        env = build_env(replies=["Tóm tắt trực tiếp [1]."])
        app = AppTest.from_function(library_page, args=(env.api,)).run()
        app.checkbox(key=f"pick-{env.chunks[0].source}").check().run()
        app.button(key="library-summarize").click().run()

        self.assertEqual(app.exception, [])
        conversations = env.conversations.list_conversations("user-a")
        self.assertEqual(len(conversations), 1)
        self.assertEqual(app.session_state["user_id"], "user-a")
        self.assertEqual(app.session_state[USER_SELECT_KEY], "user-a")
        self.assertEqual(app.session_state[CONVERSATION_KEY], conversations[0].id)
        self.assertEqual(app.session_state["action"], ("chat",))
        self.assertEqual(env.conversations.list_conversations("user-b"), ())

    def test_summary_after_selected_conversation_deleted_opens_new_conversation_with_summary(self):
        env = build_env(replies=["Đáp mở đầu [1].", "Tóm tắt sau xoá [1]."])
        first = env.api.ask("Câu mở đầu", user_id="user-a")
        app = AppTest.from_function(app_navigation_harness, args=(env.api,)).run()
        app.session_state["current_page"] = "chat"
        app.run()
        select_conversation(app, first.conversation_id)

        app.session_state["current_page"] = "library"
        app.run()
        env.api.delete_conversation("user-a", first.conversation_id)
        app.checkbox(key=f"pick-{env.chunks[0].source}").check().run()
        app.button(key="library-summarize").click().run()
        self.assertEqual(app.session_state["current_page"], "chat")
        app.run()

        self.assertEqual(app.exception, [])
        new_id = app.session_state[CONVERSATION_KEY]
        self.assertNotEqual(new_id, first.conversation_id)
        self.assertEqual([conversation.id for conversation in env.conversations.list_conversations("user-a")],
                         [new_id])
        self.assertEqual(len(user_questions(app)), 1)
        self.assertIn("Tóm tắt tài liệu", user_questions(app)[0])

    def test_summary_without_selected_creates_new_conversation_and_full_app_navigates_to_chat(self):
        self.env = build_env(replies=["Tóm tắt tài liệu chính [1]."])
        env = self.env
        app = AppTest.from_function(app_navigation_harness, args=(env.api,)).run()
        self.assertEqual(app.exception, [])

        app.session_state["current_page"] = "chat"
        app.run()
        app.selectbox(key=USER_SELECT_KEY).set_value("user-b").run()

        app.session_state["current_page"] = "library"
        app.run()
        source = env.chunks[0].source
        app.checkbox(key=f"pick-{source}").check().run()
        app.button(key="library-summarize").click().run()
        self.assertEqual(app.session_state["current_page"], "chat")
        app.run()

        self.assertEqual(app.exception, [])
        conversations_b = self.env.conversations.list_conversations("user-b")
        self.assertEqual(len(conversations_b), 1)
        self.assertEqual(self.env.conversations.list_conversations("user-a"), ())
        self.assertEqual(app.session_state[CONVERSATION_KEY], conversations_b[0].id)
        self.assertEqual(app.session_state[USER_KEY], "user-b")
        self.assertEqual(len(user_questions(app)), 1)
        self.assertIn("Tóm tắt tài liệu", user_questions(app)[0])

    def test_summary_in_selected_conversation_appends_and_opens_it(self):
        self.env = build_env(replies=["Đáp mở đầu [1].", "Tóm tắt trong hội thoại [1]."])
        env = self.env
        first = env.api.ask("Câu mở đầu", user_id="user-a")

        app = AppTest.from_function(app_navigation_harness, args=(env.api,)).run()
        app.session_state["current_page"] = "chat"
        app.run()
        select_conversation(app, first.conversation_id)
        app.session_state["current_page"] = "library"
        app.run()

        source = env.chunks[0].source
        app.checkbox(key=f"pick-{source}").check().run()
        app.button(key="library-summarize").click().run()
        app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["current_page"], "chat")
        self.assertEqual(app.session_state[CONVERSATION_KEY], first.conversation_id)
        loaded = self.env.conversations.load_conversation("user-a", first.conversation_id)
        self.assertEqual(len(loaded.exchanges), 2)
        self.assertEqual(len(user_questions(app)), 2)


class ImmediateHistoryAppendTest(unittest.TestCase):
    def test_exchange_is_in_session_history_before_reply_widgets_run(self):
        env = build_env(replies=["Ngay lập tức [1]."])
        seen = []

        def page_with_check(api, seen):
            from unittest.mock import patch

            import streamlit as st

            import ui.components.exchange as exchange_module
            from ui.views.chat import render_chat

            original = exchange_module.render_reply

            def checked_reply(exchange, *args, **kwargs):
                seen.append(any(item.record_id == exchange.record_id for item in st.session_state["history"]))
                return original(exchange, *args, **kwargs)

            def open_library():
                pass

            with patch.object(exchange_module, "render_reply", side_effect=checked_reply):
                render_chat(api, open_library)

        app = AppTest.from_function(page_with_check, args=(env.api, seen)).run()
        ask(app, "Kiểm tra thêm ngay")

        self.assertEqual(app.exception, [])
        self.assertTrue(seen)
        self.assertTrue(all(seen))


if __name__ == "__main__":
    unittest.main()
