"""Start screen layout in a real browser, without Ollama or Qdrant.

Off by default (needs Chromium). Run:
    RUN_E2E=1 python -m unittest tests.test_start_screen_layout -v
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

RUN_E2E = os.environ.get("RUN_E2E") == "1"
REPO_ROOT = Path(__file__).resolve().parent.parent
HEALTH_PATH = "/_stcore/health"
SERVER_START_SECONDS = 60
PAGE_LOAD_MS = 30_000
FONT_SETTLE_MS = 200
TOLERANCE_PX = 1

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

START_SCREEN_SCRIPT = '''import streamlit as st

from ui.components.start_screen import render_start_screen
from ui.config import STYLE_FILE

TITLES = {
    "data/a.pdf": "BÁO CÁO DOANH THU MẢNG BOOKING VÀ BÁN NHÀ – QUÝ 3/2026",
    "data/b.pdf": "BÁO CÁO KINH DOANH QUÝ 3/2026",
    "data/c.pdf": "Báo cáo mô hình kinh doanh – Mảng Booking và Bán nhà",
}


def open_library():
    pass


st.set_page_config(page_title="Start screen layout", layout="wide")
st.html(STYLE_FILE)
with st.sidebar:
    st.markdown("Tài liệu")
render_start_screen(st.empty(), TITLES, open_library)
'''

LOAD_FONTS_JS = """async () => {
    await Promise.all([
        document.fonts.load('16px "Be Vietnam Pro"', 'Bạn cần gì từ tài liệu?'),
        document.fonts.load('600 16px "Be Vietnam Pro"', 'Tìm thông tin'),
        document.fonts.load('700 32px "Be Vietnam Pro"', 'Bạn cần gì từ tài liệu?'),
    ]);
}"""

MEASURE_JS = """() => {
    const cards = [...document.querySelectorAll('[class*="st-key-home-card-"]')];
    const measuredCards = cards.map((card) => {
        const cardRect = card.getBoundingClientRect();
        const buttonRect = card.querySelector('button').getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(card.querySelector('button p'));
        const labelRect = range.getClientRects()[0];
        const titleRect = card.querySelector('p').getBoundingClientRect();
        return {
            top: cardRect.top,
            width: cardRect.width,
            height: cardRect.height,
            buttonTop: buttonRect.top,
            labelOffset: labelRect.left - cardRect.left,
            titleOffset: titleRect.left - cardRect.left,
        };
    });
    const firstCard = document.querySelector('[class*="st-key-home-card-0"]');
    const rowRect = firstCard.closest('[data-testid="stHorizontalBlock"]').getBoundingClientRect();
    const form = document.querySelector('[data-testid="stForm"]');
    const heroButtonRect = form.querySelector('button').getBoundingClientRect();
    const heroLabelRect = form.querySelector('button p').getBoundingClientRect();
    const heroInputRect = form.querySelector('[data-testid="stTextInput"]').getBoundingClientRect();
    return {
        rowWidth: rowRect.width,
        cards: measuredCards,
        heroButtonLeft: heroButtonRect.left,
        heroButtonRight: heroButtonRect.right,
        heroButtonTop: heroButtonRect.top,
        heroLabelLeft: heroLabelRect.left,
        heroLabelRight: heroLabelRect.right,
        heroInputBottom: heroInputRect.bottom,
        documentWidth: document.documentElement.scrollWidth,
        viewportWidth: window.innerWidth,
    };
}"""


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
            pass
        time.sleep(0.5)
    raise RuntimeError("Streamlit did not become healthy in time")


def stop_server(server, log):
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
    log.close()


def start_server(test_class):
    port = free_port()
    url = f"http://localhost:{port}"
    folder_context = tempfile.TemporaryDirectory()
    test_class.addClassCleanup(folder_context.cleanup)
    folder = Path(folder_context.name)
    script = folder / "start_screen_app.py"
    script.write_text(START_SCREEN_SCRIPT, encoding="utf-8")
    os.symlink(REPO_ROOT / "ui" / "static", folder / "static")
    log = tempfile.TemporaryFile(mode="w+")
    environment = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    command = [
        sys.executable, "-m", "streamlit", "run", str(script),
        "--server.port", str(port), "--server.headless", "true",
    ]
    server = subprocess.Popen(command, cwd=REPO_ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
    test_class.addClassCleanup(stop_server, server, log)
    wait_until_healthy(server, url, log)
    return url


@unittest.skipUnless(RUN_E2E and sync_playwright, "set RUN_E2E=1 and install the e2e extra")
class StartScreenLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.url = start_server(cls)
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def measure(self, width, height):
        page = self.browser.new_page(viewport={"width": width, "height": height})
        self.addCleanup(page.close)
        page.goto(self.url)
        page.wait_for_selector("[class*=st-key-home-card-]", timeout=PAGE_LOAD_MS)
        page.evaluate(LOAD_FONTS_JS)
        page.wait_for_timeout(FONT_SETTLE_MS)
        return page.evaluate(MEASURE_JS)

    def assert_card_stacks_full_width(self, metrics):
        cards = metrics["cards"]
        self.assertEqual(len(cards), 3)
        distinct_tops = {round(card["top"]) for card in cards}
        self.assertEqual(len(distinct_tops), 3)
        for card in cards:
            self.assertAlmostEqual(card["width"], metrics["rowWidth"], delta=TOLERANCE_PX)

    def test_cards_on_same_row_have_equal_height_aligned_buttons_and_left_labels(self):
        for width in (1440, 1240, 768):
            with self.subTest(viewport_width=width):
                metrics = self.measure(width, 1000)
                cards = metrics["cards"]
                self.assertEqual(len(cards), 3)
                distinct_tops = {round(card["top"]) for card in cards}
                self.assertEqual(len(distinct_tops), 1)
                heights = [card["height"] for card in cards]
                button_tops = [card["buttonTop"] for card in cards]
                self.assertLessEqual(max(heights) - min(heights), TOLERANCE_PX)
                self.assertLessEqual(max(button_tops) - min(button_tops), TOLERANCE_PX)
                for card in cards:
                    self.assertAlmostEqual(card["labelOffset"], card["titleOffset"], delta=TOLERANCE_PX)

    def test_narrow_content_with_sidebar_stacks_cards_and_keeps_hero_label_inside(self):
        for width in (1024, 900):
            with self.subTest(viewport_width=width):
                metrics = self.measure(width, 1000)
                self.assert_card_stacks_full_width(metrics)
                self.assertGreaterEqual(metrics["heroLabelLeft"], metrics["heroButtonLeft"] - TOLERANCE_PX)
                self.assertLessEqual(metrics["heroLabelRight"], metrics["heroButtonRight"] + TOLERANCE_PX)

    def test_mobile_stacks_cards_and_hero_without_horizontal_overflow(self):
        metrics = self.measure(390, 844)
        self.assert_card_stacks_full_width(metrics)
        self.assertLessEqual(metrics["documentWidth"], metrics["viewportWidth"])
        self.assertGreaterEqual(metrics["heroButtonTop"], metrics["heroInputBottom"] - TOLERANCE_PX)


if __name__ == "__main__":
    unittest.main()
