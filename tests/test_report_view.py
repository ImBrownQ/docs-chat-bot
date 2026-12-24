import dataclasses
import unittest

from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from ingestion.store import replace_source
from tests.store_fakes import make_chunk, memory_files_table, memory_table, vector_at_rank
from tests.test_ask import temporary_log_path
from ui.config import SERVICE_ERROR
from ui.services.api_client import ApiClient
from ui.state.report import CHARTS_KEY, SELECTED_KEY
from ui.views.report import (
    ADD_BUTTON,
    CHANGE_BUTTON,
    DOWNLOAD_BUTTON,
    DRAFT_NOTE,
    NEED_SELECTION,
    PENALTY_BUTTON,
    SHORTEN_BUTTON,
)

SOURCE_A = "data/hop_dong_a.pdf"
SOURCE_B = "data/hop_dong_b.pdf"
TITLE_A = "Hợp đồng thuê căn A-1205"
TITLE_B = "Hợp đồng thuê căn B-0803"
TEXT_A = ("Hợp đồng thuê căn A-1205. Tiền thuê 18.000.000 đồng, đặt cọc 36.000.000 đồng, "
          "hết hạn 30/06/2027, bên thuê trả phí quản lý. Chậm thanh toán bị phạt 0,05%/ngày.")
TEXT_B = ("Hợp đồng thuê căn B-0803. Tiền thuê 14.500.000 đồng, đặt cọc 29.000.000 đồng, "
          "hết hạn 31/03/2027.")
TABLE_TEXT = "| Căn | Tiền thuê | Đặt cọc |\n|---|---|---|\n| A-1205 | 18 | 36 |\n| B-0803 | 14.5 | 29 |"
REPLY_A = "\n".join([
    "Tiền thuê/tháng: 18.000.000 đồng [1]",
    "Đặt cọc: 36.000.000 đồng [1]",
    "Hết hạn: 30/06/2027 [1]",
    "Phí quản lý: Bên thuê [1]",
])
REPLY_B = "\n".join([
    "Tiền thuê/tháng: 14.500.000 đồng [1]",
    "Đặt cọc: 29.000.000 đồng [1]",
    "Hết hạn: 31/03/2027 [1]",
    "Phí quản lý: Không thấy trong tài liệu",
])
HIGHLIGHTS = "- B-0803 hết hạn sớm hơn [2]\n- A-1205 có phí quản lý do bên thuê trả [1]"
SHORTER = "- B-0803 rẻ hơn [2]"
PENALTY = "- Chậm thanh toán bị phạt 0,05%/ngày [1]"


class ScriptedChat:
    model = "fake-chat"

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        if not self.replies:
            raise AssertionError("unexpected extra model call")
        return AIMessage(content=self.replies.pop(0))


class DownChat:
    model = "fake-chat"

    def invoke(self, messages):
        raise ConnectionError("refused")


def page(api):
    import streamlit as st

    from ui.views.report import render_report

    def open_library():
        st.session_state["opened"] = "library"

    render_report(api, open_library)


def report_api(replies=(REPLY_A, REPLY_B, HIGHLIGHTS), chat=None):
    table = memory_table()
    files = memory_files_table()
    chunk_a = dataclasses.replace(make_chunk(0, TEXT_A), chunk_id=f"{SOURCE_A}#0", source=SOURCE_A, title=TITLE_A,
                                  pages=(3,))
    table_a = dataclasses.replace(make_chunk(1, TABLE_TEXT), chunk_id=f"{SOURCE_A}#1", source=SOURCE_A,
                                  title=TITLE_A, pages=(3,), element_kinds=("table",), table_id=f"{SOURCE_A}#t1",
                                  table_part=0)
    chunk_b = dataclasses.replace(make_chunk(2, TEXT_B), chunk_id=f"{SOURCE_B}#0", source=SOURCE_B, title=TITLE_B,
                                  pages=(2,))
    replace_source(table, [chunk_a, table_a], [vector_at_rank(0), vector_at_rank(1)])
    replace_source(table, [chunk_b], [vector_at_rank(2)])
    chat = chat or ScriptedChat(replies)
    api = ApiClient(table=table, files_table=files, chat=chat, log_path=temporary_log_path())
    return api, chat


def open_report(api, sources=(SOURCE_A, SOURCE_B), pinned=None):
    app = AppTest.from_function(page, args=(api,))
    app.session_state[SELECTED_KEY] = list(sources)
    if pinned is not None:
        app.session_state[CHARTS_KEY] = list(pinned)
    return app.run()


def markdown_text(app):
    return "\n".join(element.value for element in app.markdown)


def all_text(app):
    captions = "\n".join(element.value for element in app.caption)
    return markdown_text(app) + "\n" + captions


class ReportViewTest(unittest.TestCase):
    def test_report_shows_title_banner_highlights_table_charts_and_actions(self):
        api, chat = report_api()

        app = open_report(api)

        self.assertEqual(app.exception, [])
        self.assertEqual(app.title[0].value, "So sánh 2 tài liệu")
        shown = markdown_text(app)
        self.assertIn(f"{TITLE_A} và {TITLE_B}", shown)
        self.assertIn(DRAFT_NOTE, [warning.value for warning in app.warning])
        self.assertIn("- B-0803 hết hạn sớm hơn [2]", shown)
        self.assertIn("| Tiền thuê/tháng |", shown)
        self.assertIn("| 18.000.000 đồng |", shown)
        self.assertIn("| Không thấy trong tài liệu |", shown)
        self.assertIn("| [1] trang 3 |", shown)
        self.assertIn("Số liệu lấy nguyên từ bảng trong:", all_text(app))
        self.assertGreaterEqual(len(app.get("vega_lite_chart")), 1)
        labels = [button.label for button in app.button]
        for label in (CHANGE_BUTTON, SHORTEN_BUTTON, PENALTY_BUTTON, ADD_BUTTON):
            self.assertIn(label, labels)
        self.assertIn(DOWNLOAD_BUTTON, [button.label for button in app.get("download_button")])
        self.assertEqual(len(chat.sent), 3)

    def test_rerun_does_not_rebuild_the_report(self):
        api, chat = report_api()
        app = open_report(api)

        app.run()

        self.assertEqual(len(chat.sent), 3)

    def test_change_and_add_buttons_open_the_library(self):
        api, _chat = report_api()
        app = open_report(api)

        app.button(key="report-change").click().run()
        self.assertEqual(app.session_state["opened"], "library")
        app.button(key="report-add").click().run()
        self.assertEqual(app.session_state["opened"], "library")

    def test_shorter_rewrites_the_highlights(self):
        api, chat = report_api((REPLY_A, REPLY_B, HIGHLIGHTS, SHORTER))
        app = open_report(api)

        app.button(key="report-shorten").click().run()

        self.assertEqual(app.exception, [])
        self.assertIn(f"- {SHORTER[2:]}", markdown_text(app))
        self.assertNotIn("B-0803 hết hạn sớm hơn [2]", markdown_text(app))
        self.assertEqual(len(chat.sent), 4)

    def test_penalty_adds_a_highlight_from_the_documents(self):
        api, chat = report_api((REPLY_A, REPLY_B, HIGHLIGHTS, PENALTY))
        app = open_report(api)

        app.button(key="report-penalty").click().run()

        self.assertEqual(app.exception, [])
        self.assertIn(f"- {PENALTY[2:]}", markdown_text(app))
        self.assertEqual(len(chat.sent), 4)
        self.assertIn("Chậm thanh toán bị phạt", chat.sent[-1][1]["content"])

    def test_pinned_chart_from_chat_is_drawn_in_the_report(self):
        from ui.components.charts.drawing import BAR
        from ui.components.charts.table_data import Column, TableData
        data = TableData(("A", "B"), (Column("Thu", "", (1, 2)),), False)
        pinned = {"id": "chart-1", "data": data, "columns": ("Thu",), "kind": BAR, "key": "k", "label": "Bảng giá"}
        api, _chat = report_api((REPLY_A, REPLY_B, HIGHLIGHTS))

        app = open_report(api, pinned=[pinned])

        self.assertIn("Số liệu lấy nguyên từ bảng trong: Bảng giá", all_text(app))
        auto_count = len(app.get("vega_lite_chart"))
        app_auto = open_report(report_api((REPLY_A, REPLY_B, HIGHLIGHTS))[0])
        self.assertEqual(auto_count, len(app_auto.get("vega_lite_chart")) + 1)

    def test_fewer_than_two_sources_asks_to_pick_more(self):
        api, chat = report_api()

        app = open_report(api, sources=(SOURCE_A,))

        self.assertIn(NEED_SELECTION, [info.value for info in app.info])
        self.assertEqual(chat.sent, [])
        app.button(key="report-select").click().run()
        self.assertEqual(app.session_state["opened"], "library")

    def test_model_failure_shows_the_service_error(self):
        api = ApiClient(table=memory_table(), files_table=memory_files_table(), chat=DownChat(),
                        log_path=temporary_log_path())
        table = api.table
        chunk = dataclasses.replace(make_chunk(0, TEXT_A), chunk_id=f"{SOURCE_A}#0", source=SOURCE_A, title=TITLE_A)
        replace_source(table, [chunk], [vector_at_rank(0)])

        with self.assertLogs("ui.views.report", level="ERROR"):
            app = open_report(api)

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])

    def test_empty_highlights_show_a_fallback(self):
        api, _chat = report_api((REPLY_A, REPLY_B, "không theo mẫu"))

        app = open_report(api)

        self.assertIn("Chưa đủ thông tin để nêu điểm cần chú ý.", markdown_text(app))


if __name__ == "__main__":
    unittest.main()
