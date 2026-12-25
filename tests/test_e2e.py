"""End-to-end: the real app in a real browser, with the real store and Ollama.

Off by default (needs Ollama, Qdrant with an indexed store, and Chromium). Run:
    RUN_E2E=1 python -m unittest tests.test_e2e -v
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx

from generation.prompt import NOT_FOUND
from ingestion.qdrant import build_client
from ingestion.store import count_rows, list_sources, open_chunks
from tests.test_qa_log import read_lines
from ui.components.sources import FULL_TEXT_BUTTON
from ui.components.start_screen import HERO_BUTTON, HERO_PLACEHOLDER
from ui.views.chat import PLACEHOLDER

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:                     # the e2e extra is not installed
    sync_playwright = None

RUN_E2E = os.environ.get("RUN_E2E") == "1"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(REPO_ROOT, "ui", "app.py")
HEALTH_PATH = "/_stcore/health"
SERVER_START_SECONDS = 60
PAGE_LOAD_MS = 30_000
ANSWER_MS = 120_000                     # cold model load + reading the prompt
CITED_QUESTION = "Chính sách làm việc linh hoạt có hiệu lực từ ngày nào?"
CITED_SOURCE = "chinh_sach_lam_viec_linh_hoat_2026.pdf"
CITED_TITLE = "Chính sách làm việc linh hoạt năm 2026"
CHART_QUESTION = "Vẽ biểu đồ kế hoạch và thực chi trong \"NGÂN SÁCH CHI PHÍ PHÒNG BAN\""
OUT_OF_SCOPE_QUESTION = "Giá vé máy bay đi Đà Nẵng là bao nhiêu?"
RATING_SAVED_SECONDS = 10
SCROLL_SETTLE_MS = 1000
SCROLL_POSITION = "Math.round(document.getElementById('stMain').scrollTop)"


def free_port():
    with socket.socket() as probe:
        probe.bind(("localhost", 0))
        return probe.getsockname()[1]


def wait_until_healthy(server, url, log):
    deadline = time.monotonic() + SERVER_START_SECONDS
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log.seek(0)
            raise RuntimeError(f"Streamlit exited:\n{log.read()}")
        try:
            if httpx.get(url + HEALTH_PATH).status_code == 200:
                return
        except httpx.TransportError:
            pass                        # not listening yet
        time.sleep(0.5)
    raise RuntimeError(f"Streamlit not healthy after {SERVER_START_SECONDS} s")


def stop_server(server, log):
    server.terminate()          # only the server this test started
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
    log.close()


def start_app(test_class, settings):
    """Starts the app with these environment settings (QA_LOG_PATH, COLLECTION_PREFIX…) and a browser;
    sets url and browser on the test class and registers their cleanup."""
    test_class.url = f"http://localhost:{free_port()}"
    log = tempfile.TemporaryFile(mode="w+")
    environment = {**os.environ, **settings}
    command = [sys.executable, "-m", "streamlit", "run", APP,
               "--server.port", test_class.url.rsplit(":", 1)[1], "--server.headless", "true"]
    # Streamlit reads .streamlit/config.toml (no usage stats) from the working directory
    server = subprocess.Popen(command, cwd=REPO_ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
    test_class.addClassCleanup(stop_server, server, log)
    wait_until_healthy(server, test_class.url, log)
    playwright = sync_playwright().start()
    test_class.addClassCleanup(playwright.stop)
    test_class.browser = playwright.chromium.launch()
    test_class.addClassCleanup(test_class.browser.close)


@unittest.skipUnless(RUN_E2E and sync_playwright, "set RUN_E2E=1 and install the e2e extra")
class ChatEndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        table = open_chunks(build_client(), sparse_embedder=None)      # reads only: no keyword vectors
        if count_rows(table) == 0:
            raise RuntimeError("Empty store: run python -m ingestion.index first")
        cls.source_count = len(list_sources(table))
        temp_folder = Path(tempfile.mkdtemp())
        cls.qa_log_path = temp_folder / "qa.jsonl"                 # keep test questions out of logs/
        start_app(cls, {"QA_LOG_PATH": str(cls.qa_log_path),
                        "CONVERSATION_DB_PATH": str(temp_folder / "conversations.sqlite3")})

    def setUp(self):
        self.page = self.browser.new_page()     # a new page is a new Streamlit session
        self.addCleanup(self.page.close)
        self.page.goto(self.url)
        expect(self.page.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)

    def ask(self, question):
        hero = self.page.get_by_placeholder(HERO_PLACEHOLDER)
        if hero.count() and hero.is_visible():
            hero.fill(question)
            self.page.get_by_role("button", name=HERO_BUTTON).click()
            return
        box = self.page.get_by_placeholder(PLACEHOLDER)
        box.fill(question)
        box.press("Enter")

    def assistant_messages(self):
        return self.page.get_by_test_id("stChatMessage").filter(
            has=self.page.get_by_test_id("stChatMessageAvatarAssistant"))

    def wait_for_reply(self, reply):
        """Source cards or an alert (info, warning, error): stop waiting as soon as either shows."""
        finished = reply.locator("[class*=st-key-source-]").or_(reply.get_by_test_id("stAlertContainer"))
        expect(finished.first).to_be_visible(timeout=ANSWER_MS)

    def test_sidebar_shows_the_store(self):
        sidebar = self.page.get_by_test_id("stSidebar")
        expect(sidebar.get_by_test_id("stExpander").first).to_contain_text(f"Tài liệu ({self.source_count})")

    def test_start_screen_is_hidden_while_the_first_question_is_answered(self):
        cards = self.page.locator("[class*=st-key-home-card-]")
        examples = self.page.locator("[class*=st-key-example-] button")
        expect(cards).to_have_count(3)

        examples.first.click()

        expect(self.page.get_by_test_id("stSpinner")).to_be_visible()
        expect(cards).to_have_count(0, timeout=1000)
        expect(examples).to_have_count(0, timeout=1000)
        expect(self.page.get_by_test_id("stSpinner")).to_be_visible()      # hidden during the wait, not after it

    def scroll_position(self):
        return self.page.evaluate(SCROLL_POSITION)

    def test_opening_the_sources_does_not_move_the_page(self):
        self.page.set_viewport_size({"width": 1280, "height": 500})
        self.ask(CITED_QUESTION)
        self.wait_for_reply(self.assistant_messages().first)
        self.ask(CITED_QUESTION)
        expect(self.page.locator("[class*=st-key-rate-up-]")).to_have_count(2, timeout=ANSWER_MS)
        second_question = self.page.get_by_test_id("stChatMessage").nth(2)
        expect(second_question).to_be_in_viewport()             # a new question is brought into view
        self.page.wait_for_timeout(SCROLL_SETTLE_MS)

        sources = self.assistant_messages().nth(1).locator("[class*=st-key-source-]")
        button = sources.first.get_by_role("button", name=FULL_TEXT_BUTTON)
        button.evaluate("element => element.scrollIntoView({block: 'center'})")
        self.page.wait_for_timeout(300)
        before = self.scroll_position()
        button.click()

        expect(self.page.get_by_test_id("stDialog")).to_be_visible()
        positions = []
        for _sample in range(15):
            positions.append(self.scroll_position())
            self.page.wait_for_timeout(80)
        self.assertEqual(set(positions), {before})

    def test_question_is_answered_with_its_source(self):
        self.ask(CITED_QUESTION)

        reply = self.assistant_messages().first
        self.wait_for_reply(reply)
        expect(self.page.get_by_test_id("stAlertContentError")).to_have_count(0)
        sources = reply.locator("[class*=st-key-source-]")
        expect(sources.first).to_contain_text(CITED_TITLE)
        expect(self.page.get_by_test_id("stException")).to_have_count(0)

    def test_full_source_opens_in_a_dialog(self):
        self.ask(CITED_QUESTION)
        reply = self.assistant_messages().first
        self.wait_for_reply(reply)
        sources = reply.locator("[class*=st-key-source-]")

        sources.first.get_by_role("button", name=FULL_TEXT_BUTTON).click()

        dialog = self.page.get_by_test_id("stDialog")
        expect(dialog).to_be_visible()
        expect(dialog).to_contain_text(CITED_SOURCE)
        expect(self.page.get_by_test_id("stException")).to_have_count(0)

    def test_second_question_keeps_the_first_and_says_not_found(self):
        self.ask(CITED_QUESTION)
        self.wait_for_reply(self.assistant_messages().first)
        self.ask(OUT_OF_SCOPE_QUESTION)

        expect(self.assistant_messages()).to_have_count(2)
        second = self.assistant_messages().nth(1)
        self.wait_for_reply(second)
        expect(second.get_by_test_id("stAlertContentInfo")).to_have_text(NOT_FOUND)
        expect(self.assistant_messages().first.locator("[class*=st-key-source-]").first).to_be_visible()

    def test_chart_is_drawn_from_the_source_table(self):
        self.ask(CHART_QUESTION)

        reply = self.assistant_messages().first
        expect(reply.get_by_test_id("stVegaLiteChart").first).to_be_visible(timeout=ANSWER_MS)
        expect(self.page.get_by_test_id("stException")).to_have_count(0)

    def wait_for_rating(self):
        deadline = time.monotonic() + RATING_SAVED_SECONDS
        while time.monotonic() < deadline:
            ratings = [record for record in read_lines(self.qa_log_path) if record["type"] == "rating"]
            if ratings:
                return ratings[-1]
            time.sleep(0.2)
        self.fail(f"No rating in {self.qa_log_path} after {RATING_SAVED_SECONDS} s")

    def test_library_lists_the_store_and_selects_documents(self):
        self.page.goto(self.url + "/tai-lieu")
        expect(self.page.get_by_role("button", name="Thêm tài liệu")).to_be_visible(timeout=PAGE_LOAD_MS)
        checkboxes = self.page.locator("[class*=st-key-pick-] label")
        expect(checkboxes.first).to_be_visible()
        checkboxes.nth(0).click()
        expect(self.page.get_by_text("Đã chọn 1 tài liệu")).to_be_visible()
        checkboxes.nth(1).click()
        expect(self.page.get_by_text("Đã chọn 2 tài liệu")).to_be_visible()
        expect(self.page.get_by_role("button", name="Lập báo cáo so sánh")).to_be_enabled()

    def test_thumbs_up_is_logged(self):
        self.ask(CITED_QUESTION)
        reply = self.assistant_messages().first
        self.wait_for_reply(reply)

        reply.locator("[class*=st-key-rate-up-] button").click()

        rating = self.wait_for_rating()
        self.assertEqual(rating["rating"], "up")
        answers = [record for record in read_lines(self.qa_log_path) if record["type"] == "answer"]
        self.assertIn(rating["id"], [record["id"] for record in answers])


if __name__ == "__main__":
    unittest.main()
