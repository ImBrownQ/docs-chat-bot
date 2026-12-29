"""Conversation sidebar UI: demo accounts, CRUD, rename, soft delete and search."""
import unittest

from streamlit.testing.v1 import AppTest

from conversations.store import ConversationStore
from tests.conversation_fixtures import RecordingChat, stored_table_with_texts
from tests.conversation_ui_helpers import (
    CONVERSATION_KEY,
    DELETE_CANCEL_KEY,
    DELETE_CONFIRM_KEY,
    DELETE_KEY,
    RENAME_CANCEL_KEY,
    RENAME_INPUT_KEY,
    RENAME_KEY,
    RENAME_SAVE_KEY,
    SEARCH_KEY,
    USER_KEY,
    USER_SELECT_KEY,
    all_ui_text,
    ask,
    build_env,
    chat_page_stopped_while_answering,
    chat_page_with_starting_conversation,
    conversation_key,
    fail_exchange_inserts,
    has_key,
    open_chat_app,
    select_conversation,
    starting_rows,
    user_questions,
)
from tests.store_fakes import memory_files_table
from tests.test_ask import temporary_log_path
from tests.test_retriever import retriever_for
from ui.components.conversations import NEW_CHAT_KEY, SEARCH_TOGGLE_KEY
from ui.config import SERVICE_ERROR
from ui.services.api_client import ApiClient
from ui.services.api_types import (
    InvalidTitleError,
)
from ui.state.report import CHARTS_KEY, DRAFT_KEY, VERSIONS_KEY
from ui.state.selection import SELECTED_KEY


class DemoAccountTest(unittest.TestCase):
    def setUp(self):
        self.env = build_env(replies=["Đáp A [1].", "Đáp B [1]."])
        self.first_a = self.env.api.ask("Câu riêng của A", user_id="user-a")
        self.first_b = self.env.api.ask("Câu riêng của B", user_id="user-b")

    def test_selector_marks_demo_manual_choice_and_lists_only_active_account(self):
        app = open_chat_app(self.env.api)

        self.assertEqual(app.exception, [])
        selector = app.selectbox(key=USER_SELECT_KEY)
        self.assertEqual(selector.label, "Tài khoản demo")
        self.assertEqual(selector.value, "user-a")
        sidebar_text = " ".join(element.value for element in list(app.sidebar.markdown) + list(app.sidebar.caption))
        self.assertIn("thủ công", sidebar_text.lower())
        self.assertIn("không", sidebar_text.lower())
        sidebar_labels = [button.label for button in app.sidebar.button]
        self.assertIn("Câu riêng của A", sidebar_labels)
        self.assertNotIn("Câu riêng của B", sidebar_labels)

    def test_switching_account_clears_selection_pending_and_transients(self):
        app = open_chat_app(self.env.api)
        select_conversation(app, self.first_a.conversation_id)
        self.assertIn("Câu riêng của A", user_questions(app))

        app.session_state["pending_question"] = "câu hỏi chờ của A"
        fail_exchange_inserts(self.env.db_path)
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            ask(app, "Câu lưu lỗi của A")
        self.assertIn("Câu lưu lỗi của A", user_questions(app))
        sent_before = len(self.env.chat.sent)

        app.selectbox(key=USER_SELECT_KEY).set_value("user-b").run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state[CONVERSATION_KEY], "")
        self.assertEqual(app.session_state[USER_KEY], "user-b")
        self.assertFalse(app.session_state.get("pending_question"))
        self.assertEqual(user_questions(app), [])
        self.assertEqual(len(self.env.chat.sent), sent_before)
        sidebar_labels = [button.label for button in app.sidebar.button]
        self.assertIn("Câu riêng của B", sidebar_labels)
        self.assertNotIn("Câu riêng của A", sidebar_labels)

        select_conversation(app, self.first_b.conversation_id)
        self.assertEqual(user_questions(app), ["Câu riêng của B"])


    def test_switching_account_clears_report_state_but_switching_conversation_keeps_pinned_chart(self):
        env = build_env(replies=["Đáp một [1].", "Đáp hai [1]."])
        first = env.api.ask("Câu một", user_id="user-a")
        second = env.api.ask("Câu hai", user_id="user-a")
        app = open_chat_app(env.api)
        app.session_state[CHARTS_KEY] = [{"id": "chart-a", "data": None, "columns": (), "kind": "Cột",
                                          "key": "k", "label": "Bảng A", "source": "data/a.pdf"}]
        app.session_state[SELECTED_KEY] = ["data/a.pdf"]
        app.session_state[DRAFT_KEY] = "bản nháp"
        app.session_state[VERSIONS_KEY] = ("v1",)

        select_conversation(app, first.conversation_id)
        self.assertEqual(len(app.session_state[CHARTS_KEY]), 1)
        self.assertEqual(app.session_state[SELECTED_KEY], ["data/a.pdf"])
        self.assertEqual(app.session_state[DRAFT_KEY], "bản nháp")
        self.assertEqual(app.session_state[VERSIONS_KEY], ("v1",))

        select_conversation(app, second.conversation_id)
        self.assertEqual(len(app.session_state[CHARTS_KEY]), 1)

        app.selectbox(key=USER_SELECT_KEY).set_value("user-b").run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state.get(CHARTS_KEY))
        self.assertIsNone(app.session_state.get(SELECTED_KEY))
        self.assertIsNone(app.session_state.get(DRAFT_KEY))
        self.assertIsNone(app.session_state.get(VERSIONS_KEY))


class SidebarLayoutTest(unittest.TestCase):
    def setUp(self):
        self.env = build_env(replies=["Đáp một [1].", "Đáp hai [1]."])
        self.first = self.env.api.ask("Câu thứ nhất", user_id="user-a")
        self.second = self.env.api.ask("Câu thứ hai", user_id="user-a")

    def test_rename_and_delete_show_only_for_the_open_conversation(self):
        app = open_chat_app(self.env.api)
        self.assertFalse(has_key(app, RENAME_KEY))
        self.assertFalse(has_key(app, DELETE_KEY))

        select_conversation(app, self.first.conversation_id)

        self.assertEqual(app.exception, [])
        self.assertTrue(has_key(app, RENAME_KEY))
        self.assertTrue(has_key(app, DELETE_KEY))

    def test_account_comes_after_the_conversation_list(self):
        app = open_chat_app(self.env.api)

        keys = [element.key for element in app.sidebar if getattr(element, "key", None)]

        self.assertLess(keys.index(NEW_CHAT_KEY), keys.index(SEARCH_TOGGLE_KEY))
        self.assertLess(keys.index(SEARCH_TOGGLE_KEY), keys.index(conversation_key(self.first.conversation_id)))
        self.assertLess(keys.index(conversation_key(self.first.conversation_id)), keys.index(USER_SELECT_KEY))

    def test_search_box_opens_on_demand_and_closing_it_shows_every_conversation(self):
        app = open_chat_app(self.env.api)
        self.assertEqual([box for box in app.sidebar.text_input if box.key == SEARCH_KEY], [])

        app.button(key=SEARCH_TOGGLE_KEY).click().run()
        app.text_input(key=SEARCH_KEY).set_value("thứ nhất").run()
        self.assertFalse(has_key(app, conversation_key(self.second.conversation_id)))
        app.button(key=SEARCH_TOGGLE_KEY).click().run()

        self.assertEqual(app.exception, [])
        self.assertEqual([box for box in app.sidebar.text_input if box.key == SEARCH_KEY], [])
        self.assertTrue(has_key(app, conversation_key(self.second.conversation_id)))

    def test_switching_account_clears_the_search_text(self):
        app = open_chat_app(self.env.api)
        app.button(key=SEARCH_TOGGLE_KEY).click().run()
        app.text_input(key=SEARCH_KEY).set_value("thứ nhất").run()

        app.selectbox(key=USER_SELECT_KEY).set_value("user-b").run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.text_input(key=SEARCH_KEY).value, "")


class StartingConversationTest(unittest.TestCase):
    def setUp(self):
        self.env = build_env(replies=["Đáp một [1].", "Đáp hai [1]."])

    def ask_and_stop(self, question, conversation_id=""):
        app = AppTest.from_function(chat_page_stopped_while_answering, args=(self.env.api,))
        app.session_state["pending_question"] = question
        app.session_state[CONVERSATION_KEY] = conversation_id
        return app.run()

    def test_first_question_is_listed_before_its_answer(self):
        app = self.ask_and_stop("Phí <b>phạt</b> là bao nhiêu?")

        self.assertEqual(app.exception, [])
        [row] = starting_rows(app)
        self.assertIn("Phí &lt;b&gt;phạt&lt;/b&gt; là bao nhiêu?", row)
        self.assertEqual(self.env.conversations.list_conversations("user-a"), ())

    def test_follow_up_question_adds_no_row(self):
        first = self.env.api.ask("Câu đầu", user_id="user-a")

        app = self.ask_and_stop("Câu tiếp", first.conversation_id)

        self.assertEqual(app.exception, [])
        self.assertEqual(starting_rows(app), [])

    def test_row_stays_when_the_user_clicks_elsewhere_during_the_wait(self):
        app = AppTest.from_function(chat_page_with_starting_conversation, args=(self.env.api, "Câu đang chờ")).run()

        self.assertEqual(app.exception, [])
        [row] = starting_rows(app)
        self.assertIn("Câu đang chờ", row)

    def test_answer_replaces_the_row_with_the_stored_conversation(self):
        app = open_chat_app(self.env.api)

        ask(app, "Câu đầu tiên")

        self.assertEqual(app.exception, [])
        self.assertEqual(starting_rows(app), [])
        self.assertTrue(has_key(app, conversation_key(app.session_state[CONVERSATION_KEY])))


class ConversationListCrudSearchTest(unittest.TestCase):
    def setUp(self):
        self.env = build_env(replies=["Đáp một [1].", "Đáp hai [1].", "Đáp ba [1].", "Đáp bốn [1].", "Đáp năm [1]."])

    def test_first_question_creates_auto_titled_conversation_and_new_chat_preserves_it(self):
        app = open_chat_app(self.env.api)

        ask(app, "Chính sách nghỉ phép năm thế nào?")

        conversations = self.env.conversations.list_conversations("user-a")
        self.assertEqual(len(conversations), 1)
        self.assertEqual(conversations[0].title, "Chính sách nghỉ phép năm thế nào?")
        self.assertEqual(app.session_state[CONVERSATION_KEY], conversations[0].id)
        self.assertEqual(app.exception, [])
        self.assertTrue(has_key(app, conversation_key(conversations[0].id)))

        app.button(key=NEW_CHAT_KEY).click().run()

        self.assertEqual(app.session_state[CONVERSATION_KEY], "")
        self.assertEqual(len(app.chat_message), 0)
        self.assertEqual(len(self.env.conversations.list_conversations("user-a")), 1)
        self.assertEqual(len(self.env.conversations.load_conversation(
            "user-a", conversations[0].id).exchanges), 1)

    def test_two_conversations_switch_back_and_forth_from_sqlite_and_active_is_marked(self):
        app = open_chat_app(self.env.api)
        ask(app, "Hội thoại thứ nhất")
        first_id = app.session_state[CONVERSATION_KEY]
        app.button(key=NEW_CHAT_KEY).click().run()
        ask(app, "Hội thoại thứ hai")
        second_id = app.session_state[CONVERSATION_KEY]
        self.assertNotEqual(first_id, second_id)
        self.assertEqual(len(self.env.conversations.list_conversations("user-a")), 2)

        select_conversation(app, first_id)
        self.assertEqual(user_questions(app), ["Hội thoại thứ nhất"])
        self.assertEqual(app.button(key=conversation_key(first_id)).proto.type, "primary")
        self.assertEqual(app.button(key=conversation_key(second_id)).proto.type, "secondary")

        self.env.api.ask("Hỏi thêm từ thiết bị khác", user_id="user-a", conversation_id=first_id)
        select_conversation(app, second_id)
        self.assertEqual(user_questions(app), ["Hội thoại thứ hai"])
        select_conversation(app, first_id)
        self.assertEqual(user_questions(app), ["Hội thoại thứ nhất", "Hỏi thêm từ thiết bị khác"])

    def test_selection_reads_exchanges_added_by_another_device_on_rerun(self):
        seeded = self.env.api.ask("Câu ban đầu", user_id="user-a")
        app = open_chat_app(self.env.api)
        select_conversation(app, seeded.conversation_id)

        self.env.api.ask("Câu từ máy khác", user_id="user-a", conversation_id=seeded.conversation_id)
        self.assertEqual(user_questions(app), ["Câu ban đầu"])
        app.run()
        self.assertEqual(user_questions(app), ["Câu ban đầu", "Câu từ máy khác"])

    def test_rename_validates_empty_and_length_and_updates_sidebar(self):
        seeded = self.env.api.ask("Tiêu đề ban đầu", user_id="user-a")
        app = open_chat_app(self.env.api)
        select_conversation(app, seeded.conversation_id)

        app.button(key=RENAME_KEY).click().run()
        self.assertEqual(app.exception, [])
        app.text_input(key=RENAME_INPUT_KEY).set_value("   ").run()
        app.button(key=RENAME_SAVE_KEY).click().run()
        self.assertEqual(app.exception, [])
        self.assertTrue(app.error)
        self.assertEqual(self.env.conversations.load_conversation("user-a", seeded.conversation_id).conversation.title,
                         "Tiêu đề ban đầu")

        app.text_input(key=RENAME_INPUT_KEY).set_value("x" * 61).run()
        app.button(key=RENAME_SAVE_KEY).click().run()
        self.assertTrue(app.error)
        self.assertEqual(self.env.conversations.load_conversation("user-a", seeded.conversation_id).conversation.title,
                         "Tiêu đề ban đầu")

        app.text_input(key=RENAME_INPUT_KEY).set_value("Tên mới hội thoại").run()
        app.button(key=RENAME_SAVE_KEY).click().run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.error, [])
        loaded = self.env.conversations.load_conversation("user-a", seeded.conversation_id)
        self.assertEqual(loaded.conversation.title, "Tên mới hội thoại")
        self.assertEqual(len(loaded.exchanges), 1)
        self.assertTrue(has_key(app, conversation_key(seeded.conversation_id)))
        self.assertEqual(app.button(key=conversation_key(seeded.conversation_id)).label, "Tên mới hội thoại")
        self.assertEqual(user_questions(app), ["Tiêu đề ban đầu"])
        self.assertFalse(has_key(app, RENAME_SAVE_KEY))

    def test_rename_backend_value_errors_show_only_safe_validation_messages(self):
        seeded = self.env.api.ask("Tiêu đề cần sửa", user_id="user-a")
        base = self.env.api
        failures = {
            "Tên hợp lệ lỗi class": InvalidTitleError("Tiêu đề hội thoại tối đa 60 ký tự."),
            "Tên hợp lệ lỗi ValueError": ValueError("Tiêu đề hội thoại không được để trống."),
            "Tên lỗi kỹ thuật bí mật": ValueError("sqlite internal constraint SECRET_TECHNICAL_DETAIL"),
        }

        class FailingRenameApi:
            def __getattr__(self, name):
                return getattr(base, name)

            def rename_conversation(self, user_id, conversation_id, title):
                if title in failures:
                    raise failures[title]
                return base.rename_conversation(user_id, conversation_id, title)

        app = open_chat_app(FailingRenameApi())
        select_conversation(app, seeded.conversation_id)

        expected = {
            "Tên hợp lệ lỗi class": "Tiêu đề hội thoại tối đa 60 ký tự.",
            "Tên hợp lệ lỗi ValueError": SERVICE_ERROR,
            "Tên lỗi kỹ thuật bí mật": SERVICE_ERROR,
        }
        for typed_title, expected_message in expected.items():
            with self.subTest(title=typed_title):
                app.button(key=RENAME_KEY).click().run()
                app.text_input(key=RENAME_INPUT_KEY).set_value(typed_title).run()
                if expected_message == SERVICE_ERROR:
                    with self.assertLogs("ui.components.conversation_dialogs", level="ERROR"):
                        app.button(key=RENAME_SAVE_KEY).click().run()
                else:
                    app.button(key=RENAME_SAVE_KEY).click().run()
                self.assertEqual(app.exception, [])
                self.assertIn(expected_message, [element.value for element in app.error])
                self.assertNotIn("SECRET_TECHNICAL_DETAIL", all_ui_text(app))
                # Dialog stays open so the user can correct the title.
                self.assertTrue(has_key(app, RENAME_SAVE_KEY))
                self.assertEqual(self.env.conversations.load_conversation(
                    "user-a", seeded.conversation_id).conversation.title, "Tiêu đề cần sửa")
                app.button(key=RENAME_CANCEL_KEY).click().run()

        loaded = self.env.conversations.load_conversation("user-a", seeded.conversation_id)
        self.assertEqual(loaded.conversation.title, "Tiêu đề cần sửa")
        self.assertEqual(len(loaded.exchanges), 1)

    def test_soft_delete_confirms_hides_from_sidebar_and_search_and_keeps_database_rows(self):
        seeded = self.env.api.ask("Cuộc trò chuyện sẽ ẩn", user_id="user-a")
        app = open_chat_app(self.env.api)
        select_conversation(app, seeded.conversation_id)

        app.button(key=DELETE_KEY).click().run()
        app.button(key=DELETE_CANCEL_KEY).click().run()
        self.assertEqual(len(self.env.conversations.list_conversations("user-a")), 1)

        app.button(key=DELETE_KEY).click().run()
        app.button(key=DELETE_CONFIRM_KEY).click().run()

        self.assertEqual(app.exception, [])
        self.assertEqual(self.env.conversations.list_conversations("user-a"), ())
        self.assertEqual(self.env.conversations.search_conversations("user-a", "sẽ ẩn"), ())
        self.assertEqual(app.session_state[CONVERSATION_KEY], "")
        self.assertEqual(user_questions(app), [])
        self.assertFalse(has_key(app, conversation_key(seeded.conversation_id)))
        with ConversationStore(self.env.db_path).connection() as connection:
            row = connection.execute("SELECT deleted_at FROM conversations WHERE id = ?",
                                     (seeded.conversation_id,)).fetchone()
            count = connection.execute("SELECT COUNT(*) FROM exchanges WHERE conversation_id = ?",
                                       (seeded.conversation_id,)).fetchone()[0]
        self.assertIsNotNone(row[0])
        self.assertEqual(count, 1)

    def test_search_matches_title_question_answer_for_active_user_only_and_shows_empty_state(self):
        table = stored_table_with_texts()
        chat = RecordingChat(["Doanh thu đạt 5 tỷ [1].", "Nghỉ phép 12 ngày [1].", "Đáp B [1].", "Đáp xoá [1]."])
        api = ApiClient(table=table, files_table=memory_files_table(), retriever=retriever_for(table), chat=chat,
                        log_path=temporary_log_path(), conversations=self.env.conversations)
        api.ask("Báo cáo doanh thu quý", user_id="user-a")
        api.ask("Nghỉ phép năm bao nhiêu ngày?", user_id="user-a")
        api.ask("Báo cáo bí mật của B", user_id="user-b")
        deleted = api.ask("Từ khoá duy nhất zzz đã xoá", user_id="user-a")
        api.delete_conversation("user-a", deleted.conversation_id)

        app = open_chat_app(api)
        app.button(key=SEARCH_TOGGLE_KEY).click().run()

        app.text_input(key=SEARCH_KEY).set_value("Báo cáo doanh thu").run()
        labels = [b.label for b in app.sidebar.button]
        self.assertIn("Báo cáo doanh thu quý", labels)
        self.assertNotIn("Nghỉ phép năm bao nhiêu ngày?", labels)
        self.assertNotIn("Báo cáo bí mật của B", labels)

        app.text_input(key=SEARCH_KEY).set_value("Nghỉ phép năm").run()
        labels = [b.label for b in app.sidebar.button]
        self.assertIn("Nghỉ phép năm bao nhiêu ngày?", labels)
        self.assertNotIn("Báo cáo doanh thu quý", labels)

        app.text_input(key=SEARCH_KEY).set_value("5 tỷ").run()
        labels = [b.label for b in app.sidebar.button]
        self.assertIn("Báo cáo doanh thu quý", labels)
        self.assertNotIn("Nghỉ phép năm bao nhiêu ngày?", labels)

        app.text_input(key=SEARCH_KEY).set_value("zzz").run()
        self.assertTrue(app.sidebar.info)
        self.assertTrue(app.sidebar.info[0].value.strip())
        conv_buttons = [b for b in app.sidebar.button if (b.key or "").startswith("conversation-")]
        self.assertEqual(conv_buttons, [])

        app.text_input(key=SEARCH_KEY).set_value("từ khoá duy nhất").run()
        self.assertTrue(app.sidebar.info)


if __name__ == "__main__":
    unittest.main()
