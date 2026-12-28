import inspect
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
from streamlit.testing.v1 import AppTest

from ingestion.document_kind import AUTO_KIND, PRICE_LIST
from ingestion.models import ParseError
from ingestion.ollama import OllamaError
from ingestion.store import count_rows
from tests.store_fakes import memory_files_table, memory_table
from tests.test_index import CountingConverter, FakeEmbedder, two_section_document
from tests.test_ollama import TAGS
from tests.test_upload import tiny_docx_bytes
from ui.components.upload import BUSY_MESSAGE, INDEX_BUTTON, KEEP_KIND, KIND_KEY, close_upload_dialog, kind_choice
from ui.config import SERVICE_ERROR
from ui.services.api_client import ApiClient
from ui.state.session import UPLOAD_DIALOG_OPEN_KEY
from ui.views.library import ADD_BUTTON_KEY

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def page(api):
    # AppTest runs this function's source as a script, so imports live inside it
    from ui.views.library import render_library

    def open_chat():
        pass

    def on_report():
        pass

    render_library(api, open_chat, on_report)


def page_upload_dialog_state():
    import streamlit as st

    from ui.components.upload import close_upload_dialog
    from ui.state.session import UPLOAD_DIALOG_OPEN_KEY

    st.session_state[UPLOAD_DIALOG_OPEN_KEY] = True
    close_upload_dialog()
    st.session_state["upload_dialog_open_after_close"] = st.session_state[UPLOAD_DIALOG_OPEN_KEY]


def answer_tags(request):
    return httpx.Response(200, json=TAGS)


def refuse_connection(request):
    raise httpx.ConnectError("refused")


def ollama_client_with(handler):
    return httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(handler))


class UploadPageTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp()).resolve()
        self.table = memory_table()
        self.files_table = memory_files_table()
        self.upload_folder = self.folder / "uploads"
        self.lock = threading.Lock()

    def open_page(self, converter=None, embedder=None, handler=answer_tags, load_converter=None):
        converter = converter or CountingConverter(two_section_document())
        embedder = embedder or FakeEmbedder()
        api = ApiClient(table=self.table, files_table=self.files_table, ollama=ollama_client_with(handler),
                        embedder=embedder, load_converter=load_converter or (lambda: converter),
                        upload_lock=self.lock, upload_folder=self.upload_folder)
        return AppTest.from_function(page, args=(api,)).run()

    def open_upload(self, app):
        return app.button(key=ADD_BUTTON_KEY).click().run()

    def upload_and_index(self, app, files):
        app = self.open_upload(app)
        app.file_uploader[0].set_value(files).run()
        return app.button(key="index-uploads").click().run()

    def test_missing_ocr_shows_no_technical_word(self):
        app = self.open_upload(self.open_page(load_converter=Mock(side_effect=ParseError("thiếu Tesseract"))))

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])
        self.assertEqual(len(app.file_uploader), 0)

    def test_button_is_disabled_until_a_file_is_chosen(self):
        app = self.open_upload(self.open_page())

        self.assertEqual(app.button(key="index-uploads").label, INDEX_BUTTON)
        self.assertTrue(app.button(key="index-uploads").disabled)

    def test_uploaded_file_is_saved_indexed_and_reported(self):
        app = self.upload_and_index(self.open_page(), [("hop_dong.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual(app.exception, [])
        self.assertTrue((self.upload_folder / "hop_dong.docx").exists())
        self.assertEqual(count_rows(self.table), 2)
        self.assertEqual(len(app.success), 1)
        self.assertIn("hop_dong.docx`", app.success[0].value)
        self.assertFalse(self.lock.locked())

    def test_auto_option_requests_automatic_kind(self):
        self.assertEqual(kind_choice(KEEP_KIND), (None, False))
        self.assertEqual(kind_choice(AUTO_KIND), (None, True))
        self.assertEqual(kind_choice(PRICE_LIST), (PRICE_LIST, False))

    def test_upload_dialog_defaults_to_keeping_the_current_kind(self):
        app = self.open_upload(self.open_page())

        self.assertEqual(app.selectbox(key=KIND_KEY).value, KEEP_KIND)

    def test_upload_dialog_marks_open_and_dismiss_clears_it(self):
        app = self.open_upload(self.open_page())
        self.assertTrue(app.session_state[UPLOAD_DIALOG_OPEN_KEY])
        import ui.components.upload as upload_module

        dialog_closure = inspect.getclosurevars(upload_module.open_upload_dialog).nonlocals
        self.assertIs(dialog_closure["on_dismiss"], close_upload_dialog)

        closed = AppTest.from_function(page_upload_dialog_state).run()

        self.assertEqual(closed.exception, [])
        self.assertFalse(closed.session_state["upload_dialog_open_after_close"])

    def test_widget_accepts_only_supported_types(self):
        app = self.open_upload(self.open_page())

        self.assertEqual(sorted(app.file_uploader[0].allowed_type), [".docx", ".pdf", ".pptx", ".xlsx"])

    def test_unreadable_file_is_shown_as_an_error(self):
        converter = CountingConverter(failures={"a.docx": ParseError("hỏng")})

        app = self.upload_and_index(self.open_page(converter=converter), [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual(app.error[0].value, "`a.docx`: không mở được. File có thể bị hỏng hoặc có mật khẩu, "
                                             "hãy lưu lại rồi thêm lại.")
        self.assertEqual(len(app.success), 0)

    def test_ollama_down_is_an_error_without_a_traceback(self):
        app = self.upload_and_index(self.open_page(handler=refuse_connection),
                                    [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])

    def test_embedding_failure_is_an_error_without_a_traceback(self):
        embedder = FakeEmbedder(failure=OllamaError("Ollama báo lỗi 500: out of memory"))

        app = self.upload_and_index(self.open_page(embedder=embedder), [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])
        self.assertFalse(self.lock.locked())

    def test_files_indexed_before_an_ollama_failure_are_still_reported(self):
        embedder = FakeEmbedder(fail_on_call=2, failure=OllamaError("Ollama báo lỗi 500: out of memory"))
        files = [("a.docx", tiny_docx_bytes(), DOCX_TYPE), ("b.docx", tiny_docx_bytes(), DOCX_TYPE)]

        app = self.upload_and_index(self.open_page(embedder=embedder), files)

        self.assertEqual(len(app.success), 1)
        self.assertIn("`a.docx`", app.success[0].value)
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])

    def test_unexpected_error_releases_the_lock(self):
        app = self.upload_and_index(self.open_page(embedder=FakeEmbedder(failure=RuntimeError("bug"))),
                                    [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual(len(app.exception), 1)
        self.assertFalse(self.lock.locked())

    def test_second_upload_waits_while_one_is_running(self):
        self.lock.acquire()
        self.addCleanup(self.lock.release)

        app = self.upload_and_index(self.open_page(), [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual([warning.value for warning in app.warning], [BUSY_MESSAGE])
        self.assertEqual(count_rows(self.table), 0)


class SaveFilesTest(unittest.TestCase):
    def test_refused_file_is_reported_and_the_others_are_saved(self):
        folder = Path(tempfile.mkdtemp())
        uploads = [SimpleNamespace(name="ghi_chu.txt", getvalue=bytes), SimpleNamespace(name="a.docx", getvalue=bytes)]

        api = ApiClient(table=None, files_table=None, upload_folder=folder)
        paths, refusals = api.save_files(uploads)

        self.assertEqual(paths, [folder / "a.docx"])
        self.assertEqual(len(refusals), 1)
        self.assertIn("ghi_chu.txt", refusals[0])


if __name__ == "__main__":
    unittest.main()
