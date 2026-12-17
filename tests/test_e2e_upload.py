"""End-to-end upload: send a DOCX from the upload page, then ask about it on the chat page.

The app runs on an empty temporary store and upload folder, so the real store is never touched.
Off by default (needs Ollama, Tesseract data and Chromium). Run:
    RUN_E2E=1 python -m unittest tests.test_e2e_upload -v
"""
import tempfile
import unittest
from pathlib import Path

from tests.test_e2e import ANSWER_MS, PAGE_LOAD_MS, RUN_E2E, start_app, sync_playwright
from tests.tiny_docx import write_tiny_docx
from ui.chat_page import PLACEHOLDER
from ui.upload_page import INDEX_BUTTON

if sync_playwright:
    from playwright.sync_api import expect

UPLOAD_PATH = "/upload_view"            # st.Page names the URL after the page function
INDEX_MS = 180_000                      # first upload loads Docling's models
FILE_NAME = "quy_dinh_kho_lanh.docx"
FILE_TEXT = "Nhiệt độ kho lạnh số 3 phải giữ ở mức âm 18 độ C."
QUESTION = "Kho lạnh số 3 phải giữ nhiệt độ bao nhiêu?"


@unittest.skipUnless(RUN_E2E and sync_playwright, "set RUN_E2E=1 and install the e2e extra")
class UploadEndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.document = folder / FILE_NAME
        write_tiny_docx(str(cls.document), [FILE_TEXT])
        start_app(cls, {"DB_PATH": str(folder / "db"), "UPLOAD_FOLDER": str(folder / "uploads"),
                        "QA_LOG_PATH": str(folder / "qa.jsonl")})

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)

    def test_uploaded_file_can_be_asked_about(self):
        self.page.goto(self.url + UPLOAD_PATH)
        self.page.locator("input[type=file]").set_input_files(str(self.document), timeout=PAGE_LOAD_MS)
        self.page.get_by_role("button", name=INDEX_BUTTON).click()
        expect(self.page.get_by_test_id("stAlertContentSuccess")).to_contain_text(FILE_NAME, timeout=INDEX_MS)

        self.page.goto(self.url)
        box = self.page.get_by_placeholder(PLACEHOLDER)
        expect(box).to_be_enabled(timeout=PAGE_LOAD_MS)
        box.fill(QUESTION)
        box.press("Enter")

        reply = self.page.get_by_test_id("stChatMessage").nth(1)
        sources = reply.get_by_test_id("stExpander")
        expect(sources).to_be_visible(timeout=ANSWER_MS)
        expect(reply).to_contain_text("18")
        sources.get_by_text("Nguồn (").click()
        expect(sources).to_contain_text(FILE_NAME)


if __name__ == "__main__":
    unittest.main()
