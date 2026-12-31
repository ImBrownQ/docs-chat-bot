import dataclasses
import unittest

from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from ingestion.file_status import FileStatus, save_status
from ingestion.store import replace_source
from tests.store_fakes import make_chunk, memory_files_table, memory_table, unreachable_store, vector_at_rank
from tests.test_ask import temporary_log_path
from ui.config import SERVICE_ERROR
from ui.services.api_client import ApiClient
from ui.views.library import (
    ADD_BUTTON_KEY,
    KIND_KEY,
    NO_DOCUMENTS,
    NO_MATCH,
    SEARCH_KEY,
    SUMMARY_BUTTON,
    SUMMARY_KEY,
    SUMMARY_NONE,
)

CONTRACT_SOURCE = "data/hop_dong_a.pdf"
LEGAL_SOURCE = "data/quy_dinh.pdf"
PRICE_SOURCE = "data/bang_gia.pdf"
FAILED_SOURCE = "data/hong.pdf"
CONTRACT_TITLE = "Hợp đồng thuê căn A-1205"
LEGAL_TITLE = "Quy định phí quản lý tòa nhà"
PRICE_TITLE = "Bảng giá căn hộ tháng 12"


class SummaryChat:
    model = "fake-chat"

    def invoke(self, messages):
        return AIMessage(content="Nội dung chính [1].")


def page(api):
    import streamlit as st

    from ui.views.library import render_library

    def open_chat():
        st.session_state["action"] = ("chat",)

    render_library(api, open_chat)


def make_document(source, title, kind, status="ok", indexed_at="2026-12-12T10:00:00+07:00", in_store=True,
                  kind_chosen=False):
    return FileStatus(source=source, status=status, reason="", warnings=(), chunk_count=1,
                      in_store=in_store, content_hash="h", pipeline_key="k", indexed_at=indexed_at, kind=kind,
                      kind_chosen=kind_chosen)


def library_api():
    table = memory_table()
    files = memory_files_table()
    documents = [
        (CONTRACT_SOURCE, CONTRACT_TITLE, "Hợp đồng"),
        (LEGAL_SOURCE, LEGAL_TITLE, "Pháp lý"),
        (PRICE_SOURCE, PRICE_TITLE, "Bảng giá"),
    ]
    for index, (source, title, kind) in enumerate(documents):
        chunk = dataclasses.replace(make_chunk(index, f"Nội dung {title}"), chunk_id=f"{source}#0", source=source,
                                    title=title)
        replace_source(table, [chunk], [vector_at_rank(index)])
        save_status(files, make_document(source, title, kind))
    save_status(files, make_document(FAILED_SOURCE, "", "Khác", status="parse_error", indexed_at="", in_store=False))
    return ApiClient(table=table, files_table=files, chat=SummaryChat(), log_path=temporary_log_path())


def open_library(api=None):
    return AppTest.from_function(page, args=(api or library_api(),)).run()


def texts(app):
    return " ".join(element.value for element in app.markdown)


class LibraryTableTest(unittest.TestCase):
    def test_documents_are_listed_with_kind_date_and_status(self):
        app = open_library()

        shown = texts(app)
        self.assertEqual(app.exception, [])
        self.assertIn(CONTRACT_TITLE, shown)
        self.assertIn("Hợp đồng", shown)
        self.assertIn("12/12/2026", shown)
        self.assertIn("Sẵn sàng", shown)
        self.assertIn("Không mở được", shown)
        self.assertEqual(sorted(checkbox.key for checkbox in app.checkbox),
                      sorted([f"pick-{CONTRACT_SOURCE}", f"pick-{LEGAL_SOURCE}", f"pick-{PRICE_SOURCE}",
                              f"pick-{FAILED_SOURCE}"]))
        self.assertTrue(app.checkbox(key=f"pick-{FAILED_SOURCE}").disabled)

    def test_files_to_check_say_what_to_do_above_the_table(self):
        app = open_library()

        [warnings] = app.main.expander
        self.assertEqual(warnings.label, "1 tài liệu cần kiểm tra :material/warning:")
        self.assertEqual(warnings.icon, "")      # an icon there flickers on hover
        self.assertIn("không mở được. File có thể bị hỏng", warnings.markdown[0].value)

    def test_no_file_to_check_shows_no_warning(self):
        app = open_library(ApiClient(table=memory_table(), files_table=memory_files_table()))

        self.assertEqual(len(app.main.expander), 0)

    def test_empty_store_says_how_to_start(self):
        app = open_library(ApiClient(table=memory_table(), files_table=memory_files_table()))

        self.assertIn(NO_DOCUMENTS, [info.value for info in app.info])
        self.assertTrue(app.button(key=ADD_BUTTON_KEY).label == "Thêm tài liệu")

    def test_qdrant_down_shows_no_technical_word(self):
        table, files = unreachable_store()

        app = open_library(ApiClient(table=table, files_table=files))

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])


class DocumentKindTest(unittest.TestCase):
    def api_with_stale_kind(self, title, kind, kind_chosen):
        table = memory_table()
        files = memory_files_table()
        source = "data/a.pdf"
        chunk = dataclasses.replace(make_chunk(0, "Nội dung"), chunk_id=f"{source}#0", source=source, title=title)
        replace_source(table, [chunk], [vector_at_rank(0)])
        save_status(files, make_document(source, title, kind, kind_chosen=kind_chosen))
        return ApiClient(table=table, files_table=files)

    def test_guessed_kind_is_taken_from_the_title_when_no_one_chose_it(self):
        api = self.api_with_stale_kind(CONTRACT_TITLE, "Khác", kind_chosen=False)

        self.assertEqual(api.documents()[0].kind, "Hợp đồng")

    def test_chosen_kind_is_kept_even_when_the_title_suggests_another(self):
        api = self.api_with_stale_kind(CONTRACT_TITLE, "Bảng giá", kind_chosen=True)

        self.assertEqual(api.documents()[0].kind, "Bảng giá")


class LibraryFilterTest(unittest.TestCase):
    def test_search_filters_by_name(self):
        app = open_library()

        app.text_input(key=SEARCH_KEY).set_value("A-1205").run()

        shown = texts(app)
        self.assertIn(CONTRACT_TITLE, shown)
        self.assertNotIn(LEGAL_TITLE, shown)
        self.assertNotIn(PRICE_TITLE, shown)

    def test_kind_filter_keeps_only_that_kind(self):
        app = open_library()

        app.selectbox(key=KIND_KEY).set_value("Pháp lý").run()

        shown = texts(app)
        self.assertIn(LEGAL_TITLE, shown)
        self.assertNotIn(CONTRACT_TITLE, shown)
        self.assertNotIn(PRICE_TITLE, shown)

    def test_no_matching_document_says_so(self):
        app = open_library()

        app.text_input(key=SEARCH_KEY).set_value("không có gì").run()

        self.assertIn(NO_MATCH, [info.value for info in app.info])


class LibrarySelectionTest(unittest.TestCase):
    def test_no_selection_disables_summary(self):
        app = open_library()

        self.assertIn(SUMMARY_NONE, texts(app))
        self.assertTrue(app.button(key=SUMMARY_KEY).disabled)

    def test_one_selected_document_can_be_summarized(self):
        app = open_library()

        app.checkbox(key=f"pick-{CONTRACT_SOURCE}").check().run()

        self.assertEqual(app.button(key=SUMMARY_KEY).label, SUMMARY_BUTTON)
        self.assertFalse(app.button(key=SUMMARY_KEY).disabled)
        app.button(key=SUMMARY_KEY).click().run()

        self.assertEqual(app.session_state["action"], ("chat",))
        [exchange] = app.session_state["history"]
        self.assertEqual(exchange.answer.text, "Nội dung chính [1].")
        self.assertEqual(exchange.question, "Tóm tắt tài liệu “Hợp đồng thuê căn A-1205”")

    def test_selecting_another_document_replaces_the_first(self):
        app = open_library()

        app.checkbox(key=f"pick-{CONTRACT_SOURCE}").check().run()
        app.checkbox(key=f"pick-{LEGAL_SOURCE}").check().run()

        self.assertFalse(app.checkbox(key=f"pick-{CONTRACT_SOURCE}").value)
        self.assertTrue(app.checkbox(key=f"pick-{LEGAL_SOURCE}").value)
        self.assertIn("Đã chọn 1 tài liệu", texts(app))
        summary = app.button(key=SUMMARY_KEY)
        self.assertFalse(summary.disabled)
        summary.click().run()

        [exchange] = app.session_state["history"]
        self.assertEqual(exchange.question, "Tóm tắt tài liệu “Quy định phí quản lý tòa nhà”")

    def test_selecting_a_visible_document_replaces_a_filtered_out_one(self):
        app = open_library()
        app.checkbox(key=f"pick-{CONTRACT_SOURCE}").check().run()
        app.selectbox(key=KIND_KEY).set_value("Pháp lý").run()

        app.checkbox(key=f"pick-{LEGAL_SOURCE}").check().run()
        app.selectbox(key=KIND_KEY).set_value("Tất cả loại").run()

        self.assertFalse(app.checkbox(key=f"pick-{CONTRACT_SOURCE}").value)
        self.assertTrue(app.checkbox(key=f"pick-{LEGAL_SOURCE}").value)
        self.assertIn("Đã chọn 1 tài liệu", texts(app))
        self.assertFalse(app.button(key=SUMMARY_KEY).disabled)

    def test_unticking_the_selected_document_leaves_nothing_selected(self):
        app = open_library()

        app.checkbox(key=f"pick-{CONTRACT_SOURCE}").check().run()
        app.checkbox(key=f"pick-{CONTRACT_SOURCE}").uncheck().run()

        self.assertFalse(app.checkbox(key=f"pick-{CONTRACT_SOURCE}").value)
        self.assertIn(SUMMARY_NONE, texts(app))
        self.assertTrue(app.button(key=SUMMARY_KEY).disabled)

    def test_selection_survives_filtering(self):
        app = open_library()
        app.checkbox(key=f"pick-{CONTRACT_SOURCE}").check().run()

        app.selectbox(key=KIND_KEY).set_value("Pháp lý").run()

        self.assertIn("Đã chọn 1 tài liệu", texts(app))
        self.assertFalse(app.button(key=SUMMARY_KEY).disabled)


if __name__ == "__main__":
    unittest.main()
