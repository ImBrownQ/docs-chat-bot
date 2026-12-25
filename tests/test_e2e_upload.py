"""End-to-end upload: send a DOCX from the upload page, then ask about it on the chat page.

The app runs on its own Qdrant collections (a random prefix, deleted afterwards) and a temporary upload folder,
so the real store is never touched. Off by default (needs Ollama, Qdrant, Tesseract data and Chromium). Run:
    RUN_E2E=1 python -m unittest tests.test_e2e_upload -v
"""
import tempfile
import unittest
import uuid
from pathlib import Path

from ingestion.qdrant import build_client
from tests.test_e2e import ANSWER_MS, PAGE_LOAD_MS, RUN_E2E, start_app, sync_playwright
from tests.tiny_docx import write_tiny_docx
from ui.components.start_screen import HERO_BUTTON, HERO_PLACEHOLDER
from ui.components.upload import INDEX_BUTTON
from ui.views.library import ADD_BUTTON

if sync_playwright:
    from playwright.sync_api import expect

UPLOAD_PATH = "/tai-lieu"               # library page; the upload button opens the dialog
INDEX_MS = 180_000                      # first upload loads Docling's models
FILE_NAME = "quy_dinh_kho_lanh.docx"
FILE_LABEL = "quy dinh kho lanh"      # no heading in the file: its name, made readable
FILE_TEXT = "Nhiệt độ kho lạnh số 3 phải giữ ở mức âm 18 độ C."
QUESTION = "Kho lạnh số 3 phải giữ nhiệt độ bao nhiêu?"


def delete_collections(prefix):
    client = build_client()
    for collection in client.get_collections().collections:
        if collection.name.startswith(prefix):
            client.delete_collection(collection.name)


@unittest.skipUnless(RUN_E2E and sync_playwright, "set RUN_E2E=1 and install the e2e extra")
class UploadEndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.document = folder / FILE_NAME
        write_tiny_docx(str(cls.document), [FILE_TEXT])
        prefix = f"e2e_{uuid.uuid4().hex}_"
        cls.addClassCleanup(delete_collections, prefix)
        start_app(cls, {"COLLECTION_PREFIX": prefix, "UPLOAD_FOLDER": str(folder / "uploads"),
                        "QA_LOG_PATH": str(folder / "qa.jsonl"),
                        "CONVERSATION_DB_PATH": str(folder / "conversations.sqlite3")})

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)

    def test_uploaded_file_can_be_asked_about(self):
        self.page.goto(self.url + UPLOAD_PATH)
        self.page.get_by_role("button", name=ADD_BUTTON).click()
        self.page.locator("input[type=file]").set_input_files(str(self.document), timeout=PAGE_LOAD_MS)
        self.page.get_by_role("button", name=INDEX_BUTTON).click()
        expect(self.page.get_by_test_id("stAlertContentSuccess")).to_contain_text(FILE_NAME, timeout=INDEX_MS)

        self.page.goto(self.url)
        hero = self.page.get_by_placeholder(HERO_PLACEHOLDER)
        expect(hero).to_be_visible(timeout=PAGE_LOAD_MS)
        hero.fill(QUESTION)
        self.page.get_by_role("button", name=HERO_BUTTON).click()

        reply = self.page.get_by_test_id("stChatMessage").nth(1)
        sources = reply.locator("[class*=st-key-source-]")
        expect(sources.first).to_be_visible(timeout=ANSWER_MS)
        expect(reply).to_contain_text("18")
        expect(sources.first).to_contain_text(FILE_LABEL)


if __name__ == "__main__":
    unittest.main()
