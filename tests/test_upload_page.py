import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

import httpx
from streamlit.testing.v1 import AppTest

from ingestion.file_status import open_files_table
from ingestion.models import ParseError
from ingestion.ollama import OllamaError
from ingestion.store import count_rows, open_table
from tests.test_index import DIMENSIONS, CountingConverter, FakeEmbedder, two_section_document
from tests.test_ollama import TAGS
from tests.test_upload import tiny_docx_bytes
from ui.upload_page import BUSY_MESSAGE, INDEX_BUTTON, save_all

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def page(table, files_table, client, embedder, converter, lock, folder):
    # AppTest runs this function's source as a script, so imports live inside it
    from ui.upload_page import render_upload_page
    render_upload_page(table, files_table, client, embedder, converter, lock, folder)


def answer_tags(request):
    return httpx.Response(200, json=TAGS)


def refuse_connection(request):
    raise httpx.ConnectError("refused")


def ollama_client_with(handler):
    return httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(handler))


class UploadPageTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp()).resolve()
        self.table = open_table(str(self.folder / "db"), dimensions=DIMENSIONS)
        self.files_table = open_files_table(str(self.folder / "db"))
        self.upload_folder = self.folder / "uploads"
        self.lock = threading.Lock()

    def open_page(self, converter=None, embedder=None, handler=answer_tags):
        converter = converter or CountingConverter(two_section_document())
        embedder = embedder or FakeEmbedder()
        arguments = (self.table, self.files_table, ollama_client_with(handler), embedder, converter, self.lock,
                     self.upload_folder)
        return AppTest.from_function(page, args=arguments).run()

    def upload_and_index(self, app, files):
        app.file_uploader[0].set_value(files).run()
        return app.button(key="index-uploads").click().run()

    def test_button_is_disabled_until_a_file_is_chosen(self):
        app = self.open_page()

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

    def test_widget_accepts_only_supported_types(self):
        self.assertEqual(sorted(self.open_page().file_uploader[0].allowed_type), [".docx", ".pdf", ".pptx", ".xlsx"])

    def test_unreadable_file_is_shown_as_an_error(self):
        converter = CountingConverter(failures={"a.docx": ParseError("hỏng")})

        app = self.upload_and_index(self.open_page(converter=converter), [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertIn("hỏng", app.error[0].value)
        self.assertEqual(len(app.success), 0)

    def test_ollama_down_is_an_error_without_a_traceback(self):
        app = self.upload_and_index(self.open_page(handler=refuse_connection),
                                    [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual(app.exception, [])
        self.assertIn("Không kết nối được Ollama.", [error.value for error in app.error])

    def test_embedding_failure_is_an_error_without_a_traceback(self):
        embedder = FakeEmbedder(failure=OllamaError("Ollama báo lỗi 500: out of memory"))

        app = self.upload_and_index(self.open_page(embedder=embedder), [("a.docx", tiny_docx_bytes(), DOCX_TYPE)])

        self.assertEqual(app.exception, [])
        self.assertIn("Ollama báo lỗi 500: out of memory", [error.value for error in app.error])
        self.assertFalse(self.lock.locked())

    def test_files_indexed_before_an_ollama_failure_are_still_reported(self):
        embedder = FakeEmbedder(fail_on_call=2, failure=OllamaError("Ollama báo lỗi 500: out of memory"))
        files = [("a.docx", tiny_docx_bytes(), DOCX_TYPE), ("b.docx", tiny_docx_bytes(), DOCX_TYPE)]

        app = self.upload_and_index(self.open_page(embedder=embedder), files)

        self.assertEqual(len(app.success), 1)
        self.assertIn("uploads/a.docx", app.success[0].value)
        self.assertIn("Ollama báo lỗi 500: out of memory", [error.value for error in app.error])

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


class SaveAllTest(unittest.TestCase):
    def test_refused_file_is_reported_and_the_others_are_saved(self):
        folder = Path(tempfile.mkdtemp())
        uploads = [SimpleNamespace(name="ghi_chu.txt", getvalue=bytes), SimpleNamespace(name="a.docx", getvalue=bytes)]

        paths, refusals = save_all(uploads, folder)

        self.assertEqual(paths, [folder / "a.docx"])
        self.assertEqual(len(refusals), 1)
        self.assertIn("ghi_chu.txt", refusals[0])


if __name__ == "__main__":
    unittest.main()
