import dataclasses
import tempfile
import unittest
from pathlib import Path

from conversations.errors import ChartNotFound, ExchangeNotFound, InvalidChartError
from conversations.models import ChartColumn, ChartDraft, ChartTable
from conversations.service import ConversationService
from conversations.settings import DemoUser
from conversations.store import ConversationStore
from tests.test_conversation_service import answer_draft, make_answer, make_chunk
from ui.components.charts.table_data import read_table_parts

USERS = (DemoUser("user-a", "Người A"), DemoUser("user-b", "Người B"))

HEADER = "| Tháng | Doanh thu | Chi phí |\n|---|---|---|\n"
PART_ONE = HEADER + "| Tháng 1 | 1.234,5 | 500 |\n| Tháng 2 | 2.345,6 | 600 |"
PART_TWO = HEADER + "| Tháng 3 | 3.456,7 | 700 |"


def table_from_chunks(chunks):
    data = read_table_parts(chunks)
    columns = tuple(ChartColumn(column.name, column.unit, column.values) for column in data.columns)
    return ChartTable(labels=data.labels, columns=columns, has_total=data.has_total)


def vietnamese_table():
    first = make_chunk(0, PART_ONE, element_kinds=("table",), table_id="data/a.pdf#table-1", table_part=0)
    second = make_chunk(1, PART_TWO, element_kinds=("table",), table_id="data/a.pdf#table-1", table_part=1)
    return table_from_chunks([first, second])


def draft(table=None, **overrides):
    values = {
        "source": "data/a.pdf",
        "table_key": "data/a.pdf|data/a.pdf#table-1",
        "label": "[1] Báo cáo · trang 1–2",
        "kind": "Cột",
        "selected_columns": ("Doanh thu",),
        "table": table or vietnamese_table(),
    }
    values.update(overrides)
    return ChartDraft(**values)


def new_service(path):
    return ConversationService(ConversationStore(path), USERS)


class ChartSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "conversations.sqlite3"
        self.service = new_service(self.path)
        chunk = make_chunk(0, "Bảng doanh thu.", element_kinds=("table",))
        self.result = self.service.append_exchange(
            "user-a", None, answer_draft("Vẽ biểu đồ doanh thu", make_answer(chunks=(chunk,))))

    def test_saved_chart_round_trips_normalized_vietnamese_table_and_metadata(self):
        chart = self.service.save_chart("user-a", self.result.exchange.id, draft())

        self.assertTrue(chart.id)
        self.assertEqual(chart.position, 0)
        reopened = new_service(self.path)
        [loaded] = reopened.load_conversation("user-a", self.result.conversation.id).exchanges[0].charts

        self.assertEqual(loaded, chart)
        self.assertEqual(loaded.selected_columns, ("Doanh thu",))
        self.assertEqual(loaded.kind, "Cột")
        self.assertEqual(loaded.table.labels, ("Tháng 1", "Tháng 2", "Tháng 3"))
        self.assertEqual(loaded.table.columns[0].name, "Doanh thu")
        self.assertEqual(loaded.table.columns[0].values, (1234.5, 2345.6, 3456.7))
        self.assertEqual(loaded.table.columns[1].values, (500, 600, 700))

    def test_charts_keep_their_order_and_second_chart_gets_next_position(self):
        first = self.service.save_chart("user-a", self.result.exchange.id, draft())
        second = self.service.save_chart(
            "user-a", self.result.exchange.id,
            draft(selected_columns=("Chi phí",), kind="Đường"))

        loaded = self.service.charts_for_exchange("user-a", self.result.exchange.id)

        self.assertEqual([chart.id for chart in loaded], [first.id, second.id])
        self.assertEqual([chart.position for chart in loaded], [0, 1])
        self.assertEqual(loaded[1].kind, "Đường")
        self.assertEqual(loaded[1].selected_columns, ("Chi phí",))

    def test_updating_table_columns_or_kind_replaces_snapshot_without_duplicating(self):
        first = self.service.save_chart("user-a", self.result.exchange.id, draft())
        other_table = ChartTable(
            labels=("Quý 1", "Quý 2"),
            columns=(ChartColumn("Lợi nhuận", "triệu", (10, 20)),),
            has_total=True,
        )

        updated = self.service.save_chart(
            "user-a", self.result.exchange.id,
            draft(table=other_table, selected_columns=("Lợi nhuận",), kind="Tròn", id=first.id,
                  table_key="data/b.pdf|data/b.pdf#table-2", source="data/b.pdf"))

        reopened = new_service(self.path)
        [loaded] = reopened.load_conversation("user-a", self.result.conversation.id).exchanges[0].charts
        self.assertEqual(loaded.id, first.id)
        self.assertEqual(loaded.created_at, first.created_at)
        self.assertEqual(loaded.position, 0)
        self.assertEqual(loaded.table, other_table)
        self.assertEqual(loaded.kind, "Tròn")
        self.assertEqual(loaded.selected_columns, ("Lợi nhuận",))
        self.assertEqual(updated.id, first.id)
        self.assertEqual(len(reopened.charts_for_exchange("user-a", self.result.exchange.id)), 1)

    def test_chart_snapshot_survives_independent_of_source_chunks(self):
        first_chunk = make_chunk(0, PART_ONE, element_kinds=("table",), table_id="data/a.pdf#table-1", table_part=0)
        other_chunk = dataclasses.replace(first_chunk, text="| Tháng | Doanh thu |\n|---|---|\n| Tháng 1 | 999 |")
        table = table_from_chunks([first_chunk])
        chart = self.service.save_chart(
            "user-a", self.result.exchange.id, draft(table=table, selected_columns=("Doanh thu",)))
        self.assertEqual(other_chunk.table_id, first_chunk.table_id)

        [loaded] = self.service.charts_for_exchange("user-a", self.result.exchange.id)

        self.assertEqual(loaded.table.labels, ("Tháng 1", "Tháng 2"))
        self.assertEqual(loaded.table.columns[0].values, (1234.5, 2345.6))
        self.assertNotIn("999", str(loaded.table))
        self.assertEqual(loaded, chart)

    def test_other_account_cannot_save_or_see_charts(self):
        with self.assertRaises(ExchangeNotFound):
            self.service.save_chart("user-b", self.result.exchange.id, draft())
        with self.assertRaises(ExchangeNotFound):
            self.service.charts_for_exchange("user-b", self.result.exchange.id)
        self.assertEqual(self.service.charts_for_exchange("user-a", self.result.exchange.id), ())

    def test_unknown_chart_cannot_be_updated(self):
        with self.assertRaises(ChartNotFound):
            self.service.save_chart("user-a", self.result.exchange.id, draft(id="missing"))

    def test_invalid_chart_drafts_are_rejected(self):
        bad_drafts = [
            draft(source=""),
            draft(table_key=""),
            draft(kind=""),
            draft(selected_columns=()),
            draft(selected_columns=("Không có",)),
            draft(selected_columns=("Doanh thu", "Doanh thu")),
            draft(table=ChartTable(labels=("A", "B"), columns=(ChartColumn("X", "đ", (1,)),))),
            draft(table=ChartTable(labels=("A",), columns=(ChartColumn("X", "đ", ("1",)),))),
            draft(table=ChartTable(labels=("A",), columns=(ChartColumn("X", "đ", (1,)), ChartColumn("X", "đ", (2,))))),
            draft(position=-1),
            draft(position=True),
        ]
        for invalid in bad_drafts:
            with self.subTest(draft=invalid), self.assertRaises(InvalidChartError):
                self.service.save_chart("user-a", self.result.exchange.id, invalid)
        self.assertEqual(self.service.charts_for_exchange("user-a", self.result.exchange.id), ())


if __name__ == "__main__":
    unittest.main()
