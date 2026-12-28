import inspect
import unittest

from streamlit.testing.v1 import AppTest

from ingestion.file_status import save_status
from tests.conversation_ui_helpers import build_env
from tests.store_fakes import memory_files_table, stored_table
from tests.test_ask import temporary_log_path
from tests.test_chat_view import FixedChat
from tests.test_file_status import make_status
from tests.test_retriever import retriever_for
from ui.components.account import GUIDE_BUTTON, GUIDE_KEY, NOTE
from ui.components.exchange import render_exchange, render_new_exchange, render_reply
from ui.components.sidebar import ALERT_CLASS
from ui.components.start_screen import render_start_screen
from ui.config import APP_NAME
from ui.services.api_client import ApiClient
from ui.state.session import USER_SELECT_KEY
from ui.views.chat import render_chat
from ui.views.library import TITLE as LIBRARY_TITLE
from ui.views.library import render_library
from ui.views.report import NEED_SELECTION, render_report
from ui.views.report import TITLE as REPORT_TITLE

ADD_BUTTON = "Thêm tài liệu"


def library_page(api):
    from unittest.mock import patch

    import ui.app as app_module
    with patch.object(app_module, "connect", return_value=api):
        app_module.library_view()


def chat_page(api):
    from unittest.mock import patch

    import ui.app as app_module
    with patch.object(app_module, "connect", return_value=api):
        app_module.chat_view()


def report_page(api):
    from unittest.mock import patch

    import ui.app as app_module
    with patch.object(app_module, "connect", return_value=api):
        app_module.report_view()


class NavigationCallbacksTest(unittest.TestCase):
    def test_navigation_callbacks_are_required(self):
        cases = [
            (render_chat, "open_library"),
            (render_library, "open_chat"),
            (render_library, "on_report"),
            (render_report, "open_library"),
            (render_exchange, "open_library"),
            (render_reply, "open_library"),
            (render_new_exchange, "open_library"),
            (render_start_screen, "open_library"),
        ]
        for function, parameter in cases:
            with self.subTest(function=function.__name__, parameter=parameter):
                signature_parameter = inspect.signature(function).parameters[parameter]
                self.assertIs(signature_parameter.default, inspect.Parameter.empty)


class AppViewsTest(unittest.TestCase):
    def test_library_page_renders_without_a_name_error(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table(), chat=FixedChat(""))

        app = AppTest.from_function(library_page, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.title[0].value, LIBRARY_TITLE)
        self.assertIn(ADD_BUTTON, [button.label for button in app.button])

    def test_chat_page_renders(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table(), retriever=retriever_for(stored_table()),
                        chat=FixedChat(""), log_path=temporary_log_path())

        app = AppTest.from_function(chat_page, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.error), 0)

    def assert_shared_sidebar(self, app):
        sidebar_text = "\n".join(element.value for element in app.sidebar.markdown)
        self.assertIn(APP_NAME, sidebar_text)
        self.assertIn(GUIDE_BUTTON, [button.label for button in app.sidebar.button])

    def test_menu_marks_the_library_only_when_a_file_needs_checking(self):
        for status, marked in (("ok", False), ("no_text", True)):
            for view in (library_page, chat_page, report_page):
                with self.subTest(status=status, view=view.__name__):
                    files_table = memory_files_table()
                    save_status(files_table, make_status(source="data/b.pdf", status=status))
                    api = ApiClient(table=stored_table(), files_table=files_table,
                                    retriever=retriever_for(stored_table()), chat=FixedChat(""),
                                    log_path=temporary_log_path())

                    app = AppTest.from_function(view, args=(api,)).run()

                    self.assertEqual(app.exception, [])
                    markers = [element for element in app.sidebar.markdown if ALERT_CLASS in element.value]
                    self.assertEqual(bool(markers), marked)

    def test_account_menu_is_on_every_page(self):
        api = build_env().api
        for view in (library_page, chat_page, report_page):
            with self.subTest(view=view.__name__):
                app = AppTest.from_function(view, args=(api,)).run()

                self.assertEqual(app.exception, [])
                self.assertIn(USER_SELECT_KEY, [element.key for element in app.sidebar.selectbox])
                self.assertIn(GUIDE_KEY, [button.key for button in app.sidebar.button])

    def test_guide_says_where_documents_are_kept(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table(), chat=FixedChat(""))
        app = AppTest.from_function(library_page, args=(api,)).run()

        app.button(key=GUIDE_KEY).click().run()

        self.assertIn(NOTE, [caption.value for caption in app.caption])

    def test_shared_sidebar_appears_on_every_page(self):
        library = AppTest.from_function(
            library_page, args=(ApiClient(table=stored_table(), files_table=memory_files_table(),
                                          chat=FixedChat("")),)).run()
        chat = AppTest.from_function(
            chat_page, args=(ApiClient(table=stored_table(), files_table=memory_files_table(),
                                       retriever=retriever_for(stored_table()), chat=FixedChat(""),
                                       log_path=temporary_log_path()),)).run()
        report = AppTest.from_function(
            report_page, args=(ApiClient(table=stored_table(), files_table=memory_files_table(),
                                         chat=FixedChat("")),)).run()

        for app in (library, chat, report):
            with self.subTest(app=app):
                self.assert_shared_sidebar(app)

    def test_report_page_renders(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table(), chat=FixedChat(""))

        app = AppTest.from_function(report_page, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.title[0].value, REPORT_TITLE)
        self.assertIn(NEED_SELECTION, [info.value for info in app.info])


if __name__ == "__main__":
    unittest.main()
