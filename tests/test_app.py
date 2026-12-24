import unittest

from streamlit.testing.v1 import AppTest

from tests.store_fakes import memory_files_table, stored_table
from ui.services.api_client import ApiClient
from ui.views.library import TITLE as LIBRARY_TITLE
from ui.views.report import NEED_SELECTION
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


class AppViewsTest(unittest.TestCase):
    def test_library_page_renders_without_a_name_error(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table())

        app = AppTest.from_function(library_page, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.title[0].value, LIBRARY_TITLE)
        self.assertIn(ADD_BUTTON, [button.label for button in app.button])

    def test_chat_page_renders(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table())

        app = AppTest.from_function(chat_page, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.error), 0)

    def test_report_page_renders(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table())

        app = AppTest.from_function(report_page, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.title[0].value, REPORT_TITLE)
        self.assertIn(NEED_SELECTION, [info.value for info in app.info])


if __name__ == "__main__":
    unittest.main()
