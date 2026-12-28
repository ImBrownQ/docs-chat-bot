"""End-to-end conversations: two browser contexts syncing, app restart, snapshot/chart/rating restore.

Uses a temporary SQLite DB, temporary QA log, temporary upload folder and a random Qdrant collection prefix
that is deleted afterwards. Never touches logs/conversations.sqlite3 or logs/qa.jsonl. Run:
    RUN_E2E=1 python -m unittest tests.test_e2e_conversations -v
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from conversations.models import ExchangeDraft
from conversations.service import ConversationService
from conversations.settings import DEFAULT_DEMO_USERS
from conversations.store import ConversationStore
from generation.answer import Answer
from ingestion.embedding import build_embedder, build_sparse_embedder, embed_in_batches
from ingestion.file_status import OK, FileStatus, open_files, save_status
from ingestion.models import Chunk
from ingestion.qdrant import build_client
from ingestion.store import open_chunks, replace_source
from tests.test_e2e import (
    ANSWER_MS,
    APP,
    PAGE_LOAD_MS,
    REPO_ROOT,
    RUN_E2E,
    free_port,
    stop_server,
    sync_playwright,
    wait_until_healthy,
)
from ui.components.charts.drawing import LINE
from ui.components.charts.maker import DOWNLOAD_BUTTON as CHART_PNG_BUTTON
from ui.components.conversation_dialogs import DELETE_CONFIRM_BUTTON
from ui.components.conversations import ACTIONS_LABEL
from ui.components.sources import DOWNLOAD_BUTTON, FILE_MISSING_NOTE, FULL_TEXT_BUTTON
from ui.components.start_screen import HERO_BUTTON, HERO_PLACEHOLDER
from ui.views.chat import ORPHAN_NOTICE, PLACEHOLDER
from ui.views.library import ADD_BUTTON

if sync_playwright:
    from playwright.sync_api import expect

USER_AN = "demo-an"
USER_BINH = "demo-binh"
USERS = tuple(DEFAULT_DEMO_USERS)
USER_BY_ID = {user.user_id: user for user in USERS}

SOURCE_TITLE = "Quy định kho lạnh E2E 77"
SNAPSHOT_ANSWER = "Sản lượng kho 77 tăng từ 120 lên 340 [1]."
SYNC_QUESTION = "Nhiệt độ kho số 77 phải giữ bao nhiêu độ C?"
FOLLOW_UP_QUESTION = "Kho số 77 có bảng sản lượng các tháng không?"
RENAMED_TITLE = "Hội thoại kho 77 đã đổi tên"


def delete_collections(prefix):
    client = build_client()
    for collection in client.get_collections().collections:
        if collection.name.startswith(prefix):
            client.delete_collection(collection.name)


def launch_server(holder, url, settings):
    log = tempfile.TemporaryFile(mode="w+")
    command = [sys.executable, "-m", "streamlit", "run", APP,
               "--server.port", url.rsplit(":", 1)[1], "--server.headless", "true"]
    environment = {**os.environ, **settings}
    server = subprocess.Popen(command, cwd=REPO_ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
    holder["server"] = server
    holder["log"] = log
    try:
        wait_until_healthy(server, url, log)
    except BaseException:
        stop_server(server, log)
        raise


def close_current_server(holder):
    server = holder.get("server")
    if server is None:
        return
    if server.poll() is None:
        stop_server(server, holder["log"])
    else:
        holder["log"].close()
    holder["server"] = None


def conversation_client(db_path):
    from ui.services.conversation_service import ConversationClient

    service = ConversationService(ConversationStore(db_path), USERS)
    return ConversationClient(service)


def wait_until(predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.3)
    raise AssertionError("Condition not met before timeout")


def assistant_messages(page):
    return page.get_by_test_id("stChatMessage").filter(
        has=page.get_by_test_id("stChatMessageAvatarAssistant"))


def user_questions_locator(page):
    return page.get_by_test_id("stChatMessage").filter(
        has=page.get_by_test_id("stChatMessageAvatarUser"))


def select_demo_user(page, user_id):
    user = USER_BY_ID[user_id]
    menu = page.locator('[class*="st-key-sidebar-account-menu-"] button').first
    expect(menu).to_be_visible(timeout=PAGE_LOAD_MS)
    if user.display_name in menu.inner_text():
        return
    menu.click()
    page.get_by_role("combobox", name="Tài khoản demo").click()
    page.get_by_role("option", name=user.display_name, exact=True).click()
    expect(menu).to_contain_text(user.display_name, timeout=PAGE_LOAD_MS)


def ask_hero(page, question):
    hero = page.get_by_placeholder(HERO_PLACEHOLDER)
    expect(hero).to_be_visible(timeout=PAGE_LOAD_MS)
    hero.fill(question)
    page.get_by_role("button", name=HERO_BUTTON, exact=True).click()


def conversation_button(page, conversation_id):
    """The shown button: Streamlit also renders a hidden copy of a button that has a tooltip."""
    return page.locator(f".st-key-conversation-{conversation_id} button").filter(visible=True)


def open_conversation_by_id(page, conversation_id):
    button = conversation_button(page, conversation_id)
    expect(button).to_be_visible(timeout=PAGE_LOAD_MS)
    button.click()


def open_search(page):
    page.locator(".st-key-sidebar-search-toggle button").click()
    search = page.locator(".st-key-conversation-search input")
    expect(search).to_be_visible(timeout=PAGE_LOAD_MS)
    return search


def open_conversation_actions(page):
    page.get_by_role("button", name=ACTIONS_LABEL).click()


@unittest.skipUnless(RUN_E2E and sync_playwright, "set RUN_E2E=1 and install the e2e extra")
class ConversationEndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp_dir.cleanup)
        cls.folder = Path(cls.temp_dir.name)
        cls.prefix = f"e2e_conv_{uuid.uuid4().hex}_"
        cls.addClassCleanup(delete_collections, cls.prefix)
        cls.db_path = cls.folder / "conversations.sqlite3"
        cls.qa_log_path = cls.folder / "qa.jsonl"
        cls.source_file = cls.folder / "quy_dinh_kho_77_e2e.pdf"

        source = str(cls.source_file)
        cls.text_chunk = Chunk(
            chunk_id=f"{source}#0", source=source, title=SOURCE_TITLE, heading_path=("Nhiệt độ kho",),
            text="Quy định nhiệt độ kho số 77: nhiệt độ bắt buộc là âm 23 độ C.", pages=(1,),
            element_kinds=("paragraph",),
        )
        cls.table_chunk = Chunk(
            chunk_id=f"{source}#1", source=source, title=SOURCE_TITLE, heading_path=("Sản lượng kho",),
            text="| Tháng | Sản lượng |\n|---|---|\n| Tháng 1 | 120 |\n| Tháng 2 | 340 |", pages=(2,),
            element_kinds=("table",), table_id=f"{source}#table-1", table_part=0,
        )

        cls.settings = {
            "COLLECTION_PREFIX": cls.prefix,
            "UPLOAD_FOLDER": str(cls.folder / "uploads"),
            "QA_LOG_PATH": str(cls.qa_log_path),
            "CONVERSATION_DB_PATH": str(cls.db_path),
        }
        cls.url = f"http://localhost:{free_port()}"
        cls.holder = {}
        cls.addClassCleanup(close_current_server, cls.holder)
        cls._start_initial_server()

        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    @classmethod
    def _start_initial_server(cls):
        cls.settings.setdefault("PYTHONPATH", str(REPO_ROOT))
        launch_server(cls.holder, cls.url, cls.settings)

    def _seed_store(self):
        self.source_file.write_bytes(b"%PDF-1.4\noriginal e2e file bytes")
        client = build_client()
        chunks = [self.text_chunk, self.table_chunk]
        table = open_chunks(client, build_sparse_embedder(), prefix=self.prefix)
        vectors = embed_in_batches(build_embedder(), [chunk.text for chunk in chunks])
        replace_source(table, chunks, vectors)
        files_table = open_files(client, prefix=self.prefix)
        save_status(files_table, FileStatus(
            source=str(self.source_file), status=OK, reason="", warnings=(), chunk_count=2, in_store=True,
            content_hash="", pipeline_key="", indexed_at="2026-12-25T00:00:00+00:00", kind="Khác",
        ))

    def setUp(self):
        self._seed_store()

    def new_page(self, context):
        page = context.new_page()
        page.set_viewport_size({"width": 1440, "height": 960})
        return page

    def test_two_contexts_same_account_sync_after_refresh_and_actions_and_isolate_other_account(self):
        context_a = self.browser.new_context()
        self.addCleanup(context_a.close)
        context_b = self.browser.new_context()
        self.addCleanup(context_b.close)
        page_a = self.new_page(context_a)
        page_b = self.new_page(context_b)
        page_a.goto(self.url)
        page_b.goto(self.url)
        expect(page_a.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(page_b.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)

        select_demo_user(page_a, USER_AN)
        select_demo_user(page_b, USER_AN)

        ask_hero(page_a, SYNC_QUESTION)
        expect(page_a.locator('[class*="st-key-rate-up-"]')).to_have_count(1, timeout=ANSWER_MS)
        expect(page_a.get_by_test_id("stAlertContentError")).to_have_count(0)
        expect(page_a.get_by_test_id("stException")).to_have_count(0)

        client = conversation_client(self.db_path)
        conversations = client.list_conversations(USER_AN)
        matching = [c for c in conversations if SYNC_QUESTION in c.title]
        self.assertTrue(matching, f"Conversation for {SYNC_QUESTION!r} not saved")
        conversation = matching[0]

        page_b.reload()
        expect(page_b.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        open_conversation_by_id(page_b, conversation.id)
        expect(user_questions_locator(page_b).first).to_contain_text(SYNC_QUESTION, timeout=PAGE_LOAD_MS)
        expect(assistant_messages(page_b)).to_have_count(1, timeout=PAGE_LOAD_MS)

        follow_up_box = page_a.get_by_placeholder(PLACEHOLDER)
        expect(follow_up_box).to_be_visible(timeout=PAGE_LOAD_MS)
        follow_up_box.fill(FOLLOW_UP_QUESTION)
        follow_up_box.press("Enter")
        expect(page_a.get_by_test_id("stSpinner")).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(conversation_button(page_a, conversation.id)).to_be_visible(timeout=1000)
        expect(page_a.get_by_test_id("stSpinner")).to_be_visible()
        expect(page_a.locator('[class*="st-key-rate-up-"]')).to_have_count(2, timeout=ANSWER_MS)
        expect(page_a.get_by_test_id("stAlertContentError")).to_have_count(0)

        open_conversation_by_id(page_b, conversation.id)
        expect(user_questions_locator(page_b)).to_have_count(2, timeout=PAGE_LOAD_MS)
        expect(user_questions_locator(page_b).nth(1)).to_contain_text(FOLLOW_UP_QUESTION)

        search = open_search(page_b)
        search.fill("kho số 77")
        search.press("Enter")
        expect(conversation_button(page_b, conversation.id)).to_be_visible(timeout=PAGE_LOAD_MS)
        search.fill("tu-khoa-khong-ton-tai-98765")
        search.press("Enter")
        expect(page_b.get_by_text("Không tìm thấy hội thoại phù hợp.")).to_be_visible(timeout=PAGE_LOAD_MS)
        search.fill("")
        search.press("Enter")

        open_conversation_actions(page_b)
        page_b.locator(".st-key-rename-conversation button").click()
        dialog = page_b.get_by_test_id("stDialog")
        expect(dialog).to_be_visible(timeout=PAGE_LOAD_MS)
        dialog.locator(".st-key-rename-title-input input").fill(RENAMED_TITLE)
        dialog.get_by_role("button", name="Lưu", exact=True).click()
        expect(dialog).to_be_hidden(timeout=PAGE_LOAD_MS)
        expect(conversation_button(page_b, conversation.id)).to_contain_text(
            RENAMED_TITLE, timeout=PAGE_LOAD_MS)

        page_a.reload()
        expect(page_a.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        open_conversation_by_id(page_a, conversation.id)
        expect(user_questions_locator(page_a)).to_have_count(2, timeout=PAGE_LOAD_MS)
        expect(conversation_button(page_a, conversation.id)).to_contain_text(RENAMED_TITLE)

        select_demo_user(page_b, USER_BINH)
        expect(conversation_button(page_b, conversation.id)).to_have_count(0, timeout=PAGE_LOAD_MS)
        expect(page_b.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)

    def _seed_answer(self, user_id, question):
        service = ConversationService(ConversationStore(self.db_path), USERS)
        answer = Answer(
            text="Nhiệt độ bắt buộc của kho 77 là âm 23 độ C [1].",
            citations=((1, self.text_chunk),),
            cited=True,
            not_found=False,
            chunks=(self.text_chunk,),
        )
        return service.append_exchange(user_id, None, ExchangeDraft(
            question=question, record_id=f"e2e-seed-{uuid.uuid4().hex}", answer=answer))

    def test_search_rerun_while_answering_shows_the_answer_automatically_without_click(self):
        seeded = self._seed_answer(USER_AN, "Nhiệt độ kho số 77 là bao nhiêu?")
        cid = seeded.conversation.id
        context = self.browser.new_context()
        self.addCleanup(context.close)
        page = self.new_page(context)
        page.goto(self.url)
        expect(page.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        select_demo_user(page, USER_AN)
        open_conversation_by_id(page, cid)
        expect(assistant_messages(page)).to_have_count(1, timeout=PAGE_LOAD_MS)

        follow_up = page.get_by_placeholder(PLACEHOLDER)
        expect(follow_up).to_be_visible(timeout=PAGE_LOAD_MS)
        search = open_search(page)
        follow_up.fill("Còn yêu cầu nhiệt độ kho số 77 thì sao?")
        follow_up.press("Enter")
        expect(page.get_by_test_id("stSpinner")).to_be_visible(timeout=PAGE_LOAD_MS)
        search.fill("kho")
        search.press("Enter")
        expect(page.get_by_text("Đang trả lời…")).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(assistant_messages(page)).to_have_count(2, timeout=ANSWER_MS)
        expect(page.locator('[class*="st-key-rate-up-"]')).to_have_count(2, timeout=ANSWER_MS)
        expect(page.get_by_test_id("stException")).to_have_count(0)
        expect(page.get_by_text("Đang trả lời…")).to_have_count(0, timeout=ANSWER_MS)

    def test_first_question_search_rerun_clears_starting_row_and_waiting_caption(self):
        context = self.browser.new_context()
        self.addCleanup(context.close)
        page = self.new_page(context)
        page.goto(self.url)
        expect(page.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        select_demo_user(page, USER_AN)
        search = open_search(page)

        def remove_created_conversations():
            client = conversation_client(self.db_path)
            for conversation in client.list_conversations(USER_AN):
                if conversation.title == SYNC_QUESTION:
                    client.delete_conversation(USER_AN, conversation.id)

        self.addCleanup(remove_created_conversations)
        ask_hero(page, SYNC_QUESTION)
        expect(page.get_by_test_id("stSpinner")).to_be_visible(timeout=PAGE_LOAD_MS)
        search.fill("kho")
        search.press("Enter")
        expect(page.get_by_text("Đang trả lời…")).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(assistant_messages(page)).to_have_count(1, timeout=ANSWER_MS)
        expect(page.locator(".starting-chat")).to_have_count(0, timeout=ANSWER_MS)
        expect(page.get_by_text("Đang trả lời…")).to_have_count(0, timeout=ANSWER_MS)
        expect(page.get_by_test_id("stException")).to_have_count(0)

    def test_answer_arriving_while_upload_dialog_open_keeps_dialog_open(self):
        context = self.browser.new_context()
        self.addCleanup(context.close)
        page = self.new_page(context)
        page.goto(self.url)
        expect(page.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        select_demo_user(page, USER_AN)
        question = "Nhiệt độ kho số 77 là bao nhiêu?"

        def remove_created_conversations():
            client = conversation_client(self.db_path)
            for conversation in client.list_conversations(USER_AN):
                if conversation.title == question:
                    client.delete_conversation(USER_AN, conversation.id)

        self.addCleanup(remove_created_conversations)
        ask_hero(page, question)
        expect(page.get_by_test_id("stSpinner")).to_be_visible(timeout=PAGE_LOAD_MS)
        page.get_by_role("link", name="Tài liệu").click()
        expect(page.get_by_role("button", name=ADD_BUTTON)).to_be_visible(timeout=PAGE_LOAD_MS)
        page.get_by_role("button", name=ADD_BUTTON).click()
        dialog = page.get_by_test_id("stDialog")
        expect(dialog).to_be_visible(timeout=PAGE_LOAD_MS)

        wait_until(lambda: any(
            conversation.title == question
            for conversation in conversation_client(self.db_path).list_conversations(USER_AN)
        ))
        page.wait_for_timeout(1500)

        expect(dialog).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(page.get_by_role("button", name=ADD_BUTTON)).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(page.get_by_test_id("stException")).to_have_count(0)

        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden(timeout=PAGE_LOAD_MS)
        expect(page.get_by_role("button", name=ADD_BUTTON)).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(page.get_by_test_id("stException")).to_have_count(0)

    def test_remote_delete_while_other_browser_is_typing_keeps_question_in_hero(self):
        seeded = self._seed_answer(USER_AN, "Nhiệt độ kho số 77 là bao nhiêu?")
        cid = seeded.conversation.id
        context_a = self.browser.new_context()
        self.addCleanup(context_a.close)
        context_b = self.browser.new_context()
        self.addCleanup(context_b.close)
        page_a = self.new_page(context_a)
        page_b = self.new_page(context_b)
        page_a.goto(self.url)
        page_b.goto(self.url)
        expect(page_a.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(page_b.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        select_demo_user(page_a, USER_AN)
        select_demo_user(page_b, USER_AN)
        open_conversation_by_id(page_a, cid)
        open_conversation_by_id(page_b, cid)
        typed_question = "Câu hỏi đang gõ dở khi hội thoại bị xoá"
        chat_box = page_a.get_by_placeholder(PLACEHOLDER)
        expect(chat_box).to_be_visible(timeout=PAGE_LOAD_MS)
        chat_box.fill(typed_question)

        open_conversation_actions(page_b)
        page_b.locator(".st-key-delete-conversation button").click()
        delete_dialog = page_b.get_by_test_id("stDialog")
        expect(delete_dialog).to_be_visible(timeout=PAGE_LOAD_MS)
        delete_dialog.get_by_role("button", name=DELETE_CONFIRM_BUTTON, exact=True).click()
        expect(conversation_button(page_b, cid)).to_have_count(0, timeout=PAGE_LOAD_MS)

        chat_box.press("Enter")
        hero = page_a.get_by_placeholder(HERO_PLACEHOLDER)
        expect(hero).to_have_value(typed_question, timeout=PAGE_LOAD_MS)
        expect(page_a.get_by_text(ORPHAN_NOTICE)).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(page_a.get_by_test_id("stException")).to_have_count(0)
        self.assertEqual(conversation_client(self.db_path).list_conversations(USER_AN), ())
        expect(page_a.get_by_test_id("stChatMessage")).to_have_count(0)

    def test_restart_preserves_conversation_snapshot_sources_rating_and_chart(self):
        client = conversation_client(self.db_path)
        service = ConversationService(ConversationStore(self.db_path), USERS)

        answer = Answer(
            text=SNAPSHOT_ANSWER,
            citations=((1, self.table_chunk),),
            cited=True,
            not_found=False,
            chunks=(self.table_chunk,),
        )
        appended = service.append_exchange(USER_BINH, None, ExchangeDraft(
            question="Biểu đồ sản lượng kho 77 đã lưu", record_id=f"e2e-seed-{uuid.uuid4().hex}", answer=answer))
        cid = appended.conversation.id
        exchange_id = appended.exchange.id
        record_id = appended.exchange.record_id

        context = self.browser.new_context()
        self.addCleanup(context.close)
        page = self.new_page(context)
        page.goto(self.url)
        expect(page.get_by_placeholder(HERO_PLACEHOLDER)).to_be_visible(timeout=PAGE_LOAD_MS)
        select_demo_user(page, USER_BINH)
        open_conversation_by_id(page, cid)

        expect(page.get_by_text(SNAPSHOT_ANSWER)).to_be_visible(timeout=PAGE_LOAD_MS)
        source_card_before = page.locator('[class*="st-key-source-"]').first
        expect(source_card_before).to_contain_text(SOURCE_TITLE)
        expect(page.get_by_test_id("stVegaLiteChart").first).to_be_visible(timeout=PAGE_LOAD_MS)

        charts = wait_until(lambda: client.charts(USER_BINH, exchange_id))
        self.assertEqual(len(charts), 1)
        chart_id = charts[0].id

        # Before deletion, the source card itself offers an active original-file download.
        expect(source_card_before.locator('[data-testid="stDownloadButton"]')).to_have_count(
            1, timeout=PAGE_LOAD_MS)
        expect(source_card_before.get_by_role("button", name=DOWNLOAD_BUTTON, exact=True)).to_be_enabled()

        page.locator(f".st-key-rate-up-{record_id} button").click()
        wait_until(lambda: client.load_conversation(USER_BINH, cid).exchanges[0].rating == "up")

        kind_widget = page.get_by_role("radiogroup", name="Kiểu biểu đồ").first
        expect(kind_widget).to_be_visible(timeout=PAGE_LOAD_MS)
        kind_widget.get_by_role("radio", name=LINE, exact=True).click()
        wait_until(lambda: client.charts(USER_BINH, exchange_id)[0].kind == LINE)
        self.assertEqual([c.id for c in client.charts(USER_BINH, exchange_id)], [chart_id])

        page.get_by_role("button", name="Đưa vào báo cáo", exact=True).first.click()
        expect(page.get_by_text("Đã đưa vào báo cáo.").first).to_be_visible(timeout=PAGE_LOAD_MS)
        self.assertEqual(len(client.charts(USER_BINH, exchange_id)), 1)

        # Restart the Streamlit process on the same DB, then remove original file AND temp Qdrant data.
        close_current_server(self.holder)
        self.source_file.unlink()
        delete_collections(self.prefix)
        launch_server(self.holder, self.url, self.settings)

        fresh_context = self.browser.new_context()
        self.addCleanup(fresh_context.close)
        fresh = self.new_page(fresh_context)
        fresh.goto(self.url)
        select_demo_user(fresh, USER_BINH)
        open_conversation_by_id(fresh, cid)

        self.assertEqual(fresh.get_by_test_id("stException").count(), 0)
        expect(fresh.get_by_text(SNAPSHOT_ANSWER)).to_be_visible(timeout=PAGE_LOAD_MS)
        source_card = fresh.locator('[class*="st-key-source-"]').first
        expect(source_card).to_contain_text(SOURCE_TITLE, timeout=PAGE_LOAD_MS)

        # Wait until the chart and its own PNG download are fully rendered before counting downloads.
        chart_card = fresh.locator('[class*="st-key-chart-card-"]').first
        expect(fresh.get_by_test_id("stVegaLiteChart").first).to_be_visible(timeout=PAGE_LOAD_MS)
        chart_download = chart_card.get_by_role("button", name=CHART_PNG_BUTTON, exact=True)
        expect(chart_download).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(chart_download).to_be_enabled()

        # Source-file download is disabled with a note; only the chart PNG download remains active on the page.
        source_download = source_card.get_by_role("button", name=DOWNLOAD_BUTTON, exact=True)
        expect(source_download).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(source_download).to_be_disabled()
        expect(source_card.locator('[data-testid="stDownloadButton"]')).to_have_count(0)
        expect(source_card.get_by_text(FILE_MISSING_NOTE, exact=True)).to_be_visible()
        expect(fresh.locator('[data-testid="stDownloadButton"]')).to_have_count(1)
        expect(chart_card.locator('[data-testid="stDownloadButton"]')).to_have_count(1)

        rating_primary = fresh.locator(f'.st-key-rate-up-{record_id} [data-testid="stBaseButton-primary"]')
        expect(rating_primary).to_have_count(1, timeout=PAGE_LOAD_MS)
        restored_charts = client.charts(USER_BINH, exchange_id)
        self.assertEqual(len(restored_charts), 1)
        self.assertEqual(restored_charts[0].kind, LINE)
        self.assertEqual(restored_charts[0].table.labels, ("Tháng 1", "Tháng 2"))
        self.assertEqual(restored_charts[0].table.columns[0].values, (120, 340))

        fresh.get_by_role("button", name=FULL_TEXT_BUTTON, exact=True).first.click()
        dialog = fresh.get_by_test_id("stDialog")
        expect(dialog).to_be_visible(timeout=PAGE_LOAD_MS)
        expect(dialog).to_contain_text("340")
        expect(dialog).to_contain_text(self.source_file.name)
        fresh.keyboard.press("Escape")
        expect(dialog).to_be_hidden(timeout=PAGE_LOAD_MS)

        # Soft delete through the confirmation dialog returns to the start screen and keeps DB rows.
        open_conversation_actions(fresh)
        fresh.locator(".st-key-delete-conversation button").click()
        delete_dialog = fresh.get_by_test_id("stDialog")
        expect(delete_dialog).to_be_visible(timeout=PAGE_LOAD_MS)
        delete_dialog.get_by_role("button", name=DELETE_CONFIRM_BUTTON, exact=True).click()
        expect(user_questions_locator(fresh)).to_have_count(0, timeout=PAGE_LOAD_MS)
        expect(fresh.locator(f".st-key-conversation-{cid} button")).to_have_count(0, timeout=PAGE_LOAD_MS)
        with sqlite3.connect(str(self.db_path)) as connection:
            row = connection.execute("SELECT deleted_at FROM conversations WHERE id = ?", (cid,)).fetchone()
            exchanges = connection.execute("SELECT COUNT(*) FROM exchanges WHERE conversation_id = ?",
                                           (cid,)).fetchone()[0]
        self.assertIsNotNone(row[0])
        self.assertEqual(exchanges, 1)


if __name__ == "__main__":
    unittest.main()
