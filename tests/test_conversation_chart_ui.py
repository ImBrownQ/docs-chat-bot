"""Conversation chart UI: persisted table choices, multi-part tables and chart snapshots."""
import dataclasses
import json
import unittest

from conversations.store import ConversationStore
from tests.conversation_fixtures import make_api
from tests.conversation_ui_helpers import (
    CONVERSATION_KEY,
    FixedRetriever,
    ask,
    build_env,
    chart_data_rows,
    chart_table_selects,
    open_chat_app,
    reopen_api,
    select_conversation,
    table_chunk,
)
from tests.store_fakes import memory_table
from ui.components.charts.drawing import BAR, LINE
from ui.services.api_types import (
    ChartColumn,
    ChartDraft,
    ChartTable,
)
from ui.state.report import CHARTS_KEY


class ChartPersistenceUiTest(unittest.TestCase):
    def setUp(self):
        self.text_one = ("| Tháng | Doanh thu | Chi phí |\n|---|---|---|\n"
                         "| Tháng 1 | 1.234,5 | 500 |\n| Tháng 2 | 2.345,6 | 600 |")
        self.text_two = "| Mục | Số lượng |\n|---|---|\n| A | 7 |\n| B | 9 |"
        self.first = table_chunk(self.text_one, table_id="data/bang.pdf#table-1", part=0)
        self.second = dataclasses.replace(
            table_chunk(self.text_two, table_id="data/bang.pdf#table-2", part=0),
            chunk_id="data/bang.pdf#10", pages=(2,),
        )
        self.env = build_env(chunks=[self.first, self.second], replies=["Doanh thu tháng 1 là 1.234,5 [1]."])

    def test_default_saved_updates_in_place_and_restores_exact_snapshot_without_qdrant(self):
        app = open_chat_app(self.env.api)
        ask(app, "Vẽ biểu đồ doanh thu")
        self.assertEqual(app.exception, [])

        cid = app.session_state[CONVERSATION_KEY]
        exchange_id = self.env.conversations.load_conversation("user-a", cid).exchanges[0].exchange_id

        charts = self.env.api.exchange_charts("user-a", exchange_id)
        self.assertEqual(len(charts), 1)
        first_chart_id = charts[0].id
        self.assertEqual(charts[0].kind, BAR)

        app.run()
        self.assertEqual(len(self.env.api.exchange_charts("user-a", exchange_id)), 1)

        app.segmented_control[0].set_value(LINE).run()
        charts = self.env.api.exchange_charts("user-a", exchange_id)
        self.assertEqual(len(charts), 1)
        self.assertEqual(charts[0].id, first_chart_id)
        self.assertEqual(charts[0].kind, LINE)

        app.pills[0].set_value(["Chi phí"]).run()
        charts = self.env.api.exchange_charts("user-a", exchange_id)
        self.assertEqual(len(charts), 1)
        self.assertEqual(charts[0].id, first_chart_id)
        self.assertEqual(charts[0].selected_columns, ("Chi phí",))

        table_selects = chart_table_selects(app)
        self.assertTrue(table_selects)
        self.assertEqual(len(table_selects[0].options), 2)
        table_selects[0].set_value("data/bang.pdf|data/bang.pdf#table-2").run()
        charts = self.env.api.exchange_charts("user-a", exchange_id)
        self.assertEqual(len(charts), 1)
        self.assertEqual(charts[0].id, first_chart_id)
        self.assertEqual(charts[0].table_key, "data/bang.pdf|data/bang.pdf#table-2")
        self.assertEqual(charts[0].table.labels, ("A", "B"))

        exact_table = ChartTable(
            labels=("Nhãn X", "Nhãn Y"),
            columns=(ChartColumn("Cột lạ", "triệu", (11.25, 42.5)),),
            has_total=True,
        )
        self.env.api.save_chart("user-a", exchange_id, ChartDraft(
            source="data/bang.pdf", table_key="data/bang.pdf|bang-snapshot-rieng", label="[1] Bảng snapshot đã lưu",
            kind=BAR, selected_columns=("Cột lạ",), table=exact_table, id=first_chart_id,
        ))

        fresh_api = reopen_api(self.env, table=memory_table())
        fresh = open_chat_app(fresh_api)
        select_conversation(fresh, cid)

        self.assertEqual(fresh.exception, [])
        self.assertEqual(len(fresh.get("vega_lite_chart")), 1)
        spec = json.loads(fresh.get("vega_lite_chart")[0].proto.spec)
        self.assertEqual(spec["mark"]["type"], "bar")
        self.assertEqual(chart_data_rows(fresh, 0), [("Nhãn X", 11.25), ("Nhãn Y", 42.5)])
        self.assertIn("Cột lạ", spec["encoding"]["color"]["scale"]["domain"])
        self.assertEqual(fresh.pills[0].value, ["Cột lạ"])
        self.assertEqual(fresh.segmented_control[0].value, BAR)

        downloads = [b for b in fresh.get("download_button") if b.label == "Tải hình"]
        self.assertTrue(downloads)
        [pin] = [b for b in fresh.button if b.label == "Đưa vào báo cáo"]
        pin.click().run()
        self.assertEqual(fresh.exception, [])
        self.assertTrue(fresh.session_state[CHARTS_KEY])
        self.assertEqual(len(self.env.api.exchange_charts("user-a", exchange_id)), 1)


    def test_chart_question_selects_second_table_and_keeps_both_choices_across_rerun(self):
        retriever = FixedRetriever([self.first])
        api = make_api(self.env.table, self.env.chat, self.env.conversations, retriever=retriever,
                       log_path=self.env.log_path)
        app = open_chat_app(api)
        ask(app, "Vẽ biểu đồ doanh thu")

        selects = chart_table_selects(app)
        self.assertEqual(len(selects), 1)
        self.assertEqual(len(selects[0].options), 2)
        selects[0].set_value("data/bang.pdf|data/bang.pdf#table-2").run()

        self.assertEqual(app.exception, [])
        self.assertEqual(chart_data_rows(app, 0), [("A", 7.0), ("B", 9.0)])
        cid = app.session_state[CONVERSATION_KEY]
        exchange_id = self.env.conversations.load_conversation("user-a", cid).exchanges[0].exchange_id
        charts = self.env.api.exchange_charts("user-a", exchange_id)
        self.assertEqual(len(charts), 1)
        self.assertEqual(charts[0].table_key, "data/bang.pdf|data/bang.pdf#table-2")

        app.run()
        self.assertEqual(app.exception, [])
        self.assertEqual(chart_table_selects(app)[0].value, "data/bang.pdf|data/bang.pdf#table-2")
        self.assertEqual(chart_data_rows(app, 0), [("A", 7.0), ("B", 9.0)])
        self.assertEqual(
            self.env.api.exchange_charts("user-a", exchange_id)[0].table_key,
            "data/bang.pdf|data/bang.pdf#table-2",
        )

    def test_switching_away_and_back_keeps_all_rows_of_multi_part_table_snapshot(self):
        header = "| Tháng | Doanh thu |\n|---|---|\n"
        part_one = table_chunk(header + "| Tháng 1 | 10 |\n| Tháng 2 | 20 |", part=0)
        part_two = dataclasses.replace(
            table_chunk(header + "| Tháng 3 | 30 |\n| Tháng 4 | 40 |", part=1),
            chunk_id="data/bang.pdf#1", pages=(2,),
        )
        other = dataclasses.replace(
            table_chunk("| Mục | Số lượng |\n|---|---|\n| A | 7 |\n| B | 9 |",
                        table_id="data/bang.pdf#table-2", part=0),
            chunk_id="data/bang.pdf#2",
        )
        env = build_env(chunks=[part_one, part_two, other], replies=["Đáp [1]."])
        api = make_api(env.table, env.chat, env.conversations, retriever=FixedRetriever([part_one]),
                       log_path=env.log_path)
        app = open_chat_app(api)
        ask(app, "Vẽ biểu đồ")
        options = chart_table_selects(app)[0].options
        self.assertEqual(len(options), 2)

        chart_table_selects(app)[0].set_value("data/bang.pdf|data/bang.pdf#table-2").run()
        chart_table_selects(app)[0].set_value("data/bang.pdf|data/bang.pdf#table-1").run()

        self.assertEqual(app.exception, [])
        self.assertEqual(chart_data_rows(app, 0), [
            ("Tháng 1", 10.0), ("Tháng 2", 20.0), ("Tháng 3", 30.0), ("Tháng 4", 40.0),
        ])
        cid = app.session_state[CONVERSATION_KEY]
        exchange_id = env.conversations.load_conversation("user-a", cid).exchanges[0].exchange_id
        [chart] = env.api.exchange_charts("user-a", exchange_id)
        self.assertEqual(chart.table.labels, ("Tháng 1", "Tháng 2", "Tháng 3", "Tháng 4"))

    def test_restored_exchange_with_empty_qdrant_keeps_every_table_choice(self):
        api = make_api(self.env.table, self.env.chat, self.env.conversations, retriever=FixedRetriever([self.first]),
                       log_path=self.env.log_path)
        app = open_chat_app(api)
        ask(app, "Vẽ biểu đồ doanh thu")
        cid = app.session_state[CONVERSATION_KEY]
        expected = chart_table_selects(app)[0].options

        fresh = open_chat_app(reopen_api(self.env, table=memory_table()))
        select_conversation(fresh, cid)

        self.assertEqual(fresh.exception, [])
        self.assertEqual(chart_table_selects(fresh)[0].options, expected)
        self.assertEqual(len(fresh.get("vega_lite_chart")), 1)

    def test_exchange_without_table_chunks_falls_back_to_retrieved_answer_chunks(self):
        env = build_env(chunks=[self.first, self.second], replies=["Doanh thu [1]."])
        api = make_api(env.table, env.chat, env.conversations, retriever=FixedRetriever([self.first]),
                       log_path=env.log_path)
        exchange = api.ask("Doanh thu thế nào?", user_id="user-a")
        with ConversationStore(env.db_path).connection() as connection:
            connection.execute("DELETE FROM exchange_chunks WHERE role = 'chart_table'")

        app = open_chat_app(reopen_api(env, table=memory_table()))
        select_conversation(app, exchange.conversation_id)

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.get("vega_lite_chart")), 1)
        self.assertEqual(chart_data_rows(app, 0), [
            ("Tháng 1", 1234.5), ("Tháng 2", 2345.6),
        ])


class MultipleSavedChartsRestoreTest(unittest.TestCase):
    def test_exchange_with_two_chart_snapshots_restores_both_in_order(self):
        env = build_env()
        exchange = env.api.ask("Hỏi bảng", user_id="user-a")
        # Seed two snapshots directly through service API.
        service = env.conversations.service
        table = ChartTable(labels=("Q1", "Q2"), columns=(ChartColumn("Doanh thu", "", (100, 250)),))
        first = service.save_chart("user-a", exchange.exchange_id, ChartDraft(
            source="data/a.pdf", table_key="data/a.pdf|t1", label="Bảng 1", kind=BAR,
            selected_columns=("Doanh thu",), table=table, position=0))
        table_two = ChartTable(labels=("Tháng A", "Tháng B"), columns=(ChartColumn("Lợi nhuận", "", (7, 8)),))
        second = service.save_chart("user-a", exchange.exchange_id, ChartDraft(
            source="data/a.pdf", table_key="data/a.pdf|t2", label="Bảng 2", kind=BAR,
            selected_columns=("Lợi nhuận",), table=table_two, position=1))

        app = open_chat_app(reopen_api(env))
        select_conversation(app, exchange.conversation_id)

        self.assertEqual(app.exception, [])
        vegas = app.get("vega_lite_chart")
        self.assertEqual(len(vegas), 2)
        self.assertEqual(chart_data_rows(app, 0), [("Q1", 100.0), ("Q2", 250.0)])
        self.assertEqual(chart_data_rows(app, 1), [("Tháng A", 7.0), ("Tháng B", 8.0)])
        self.assertNotEqual(first.id, second.id)

        app.run()
        stored_charts = service.charts_for_exchange("user-a", exchange.exchange_id)
        self.assertEqual(len(stored_charts), 2)
        self.assertEqual([chart.id for chart in stored_charts], [first.id, second.id])


if __name__ == "__main__":
    unittest.main()
