import dataclasses
import unittest

from conversations.errors import ConversationError
from conversations.models import ChartColumn, ChartDraft, ChartTable
from tests.conversation_fixtures import (
    RecordingChat,
    make_api,
    make_conversation_client,
    stored_table_with_texts,
    temporary_db_path,
)
from tests.store_fakes import make_chunk, memory_table, replace_source, vector_at_rank
from tests.test_ask import temporary_log_path
from tests.test_qa_log import read_lines
from ui.components.charts.table_data import read_table_parts
from ui.services.api_types import RatingRejectedError

TABLE_TEXT = "| Tháng | Doanh thu |\n|---|---|\n| Tháng 1 | 1.234,5 |\n| Tháng 2 | 2.345,6 |"


def table_with_chart_chunk():
    table = memory_table()
    base = make_chunk(0, TABLE_TEXT)
    chunk = dataclasses.replace(base, element_kinds=("table",), table_id="data/a.pdf#table-1", table_part=0)
    replace_source(table, [chunk], [vector_at_rank(0)])
    return table, chunk


def chart_draft(chunk, **overrides):
    data = read_table_parts([chunk])
    columns = tuple(ChartColumn(column.name, column.unit, column.values) for column in data.columns)
    table = ChartTable(labels=data.labels, columns=columns, has_total=data.has_total)
    values = {
        "source": chunk.source,
        "table_key": f"{chunk.source}|{chunk.table_id}",
        "label": "[1] Tiêu đề · trang 1",
        "kind": "Cột",
        "selected_columns": ("Doanh thu",),
        "table": table,
    }
    values.update(overrides)
    return ChartDraft(**values)


class RatingApiTest(unittest.TestCase):
    def setUp(self):
        self.path = temporary_db_path()
        self.conversations = make_conversation_client(self.path)
        self.log_path = temporary_log_path()
        self.api = make_api(stored_table_with_texts(), RecordingChat(["Đáp [1]."]), self.conversations,
                            log_path=self.log_path)
        self.exchange = self.api.ask("Hỏi gì?", user_id="user-a")

    def test_rating_updates_sqlite_and_still_logs_rating_record(self):
        self.api.rate(self.exchange.record_id, "up", user_id="user-a")

        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertEqual(loaded.rating, "up")
        records = read_lines(self.log_path)
        self.assertEqual([record["type"] for record in records], ["answer", "rating"])
        self.assertEqual((records[1]["id"], records[1]["rating"]), (self.exchange.record_id, "up"))

        self.api.rate(self.exchange.record_id, "down", user_id="user-a", exchange_id=self.exchange.exchange_id)
        reopened = make_conversation_client(self.path)
        reloaded = reopened.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertEqual(reloaded.rating, "down")
        self.assertEqual(read_lines(self.log_path)[-1]["rating"], "down")

    def test_persisted_rating_returns_the_updated_exchange(self):
        result = self.api.rate(self.exchange.record_id, "up", user_id="user-a",
                               exchange_id=self.exchange.exchange_id)

        self.assertEqual(result.exchange_id, self.exchange.exchange_id)
        self.assertEqual(result.conversation_id, self.exchange.conversation_id)
        self.assertEqual(result.question, self.exchange.question)
        self.assertEqual(result.record_id, self.exchange.record_id)
        self.assertEqual(result.answer, self.exchange.answer)
        self.assertEqual(result.rating, "up")
        self.assertEqual(result.status, "answered")

        cleared = self.api.rate(self.exchange.record_id, None, user_id="user-a")
        self.assertIsNotNone(cleared)
        self.assertIsNone(cleared.rating)
        self.assertEqual(read_lines(self.log_path)[-1]["rating"], None)

    def test_legacy_rate_without_user_still_logs_qa_and_returns_none(self):
        result = self.api.rate(self.exchange.record_id, "up")

        self.assertIsNone(result)
        records = read_lines(self.log_path)
        self.assertEqual([record["type"] for record in records], ["answer", "rating"])
        self.assertEqual((records[1]["id"], records[1]["rating"]), (self.exchange.record_id, "up"))

    def test_legacy_rate_with_user_but_without_conversation_store_still_logs_qa(self):
        api = make_api(stored_table_with_texts(), RecordingChat(["Đáp [1]."]), log_path=self.log_path)
        exchange = api.ask("Hỏi gì?")

        result = api.rate(exchange.record_id, "down", user_id="user-a")

        self.assertIsNone(result)
        self.assertEqual(read_lines(self.log_path)[-1]["rating"], "down")

    def test_sqlite_rating_failure_still_logs_qa_and_returns_none(self):
        from conversations.store import ConversationStore
        with ConversationStore(self.path).connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_rating BEFORE UPDATE OF rating ON exchanges "
                "BEGIN SELECT RAISE(ABORT, 'rating update failed'); END")

        with self.assertLogs("ui.services.exchange_flow", level="ERROR") as logs:
            result = self.api.rate(self.exchange.record_id, "up", user_id="user-a",
                                   exchange_id=self.exchange.exchange_id)

        self.assertIsNone(result)
        records = read_lines(self.log_path)
        self.assertEqual([record["type"] for record in records], ["answer", "rating"])
        self.assertEqual((records[1]["id"], records[1]["rating"]), (self.exchange.record_id, "up"))
        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertIsNone(loaded.rating)
        self.assertTrue(any("Saving rating" in line for line in logs.output))

    def test_transient_exchange_missing_from_sqlite_still_logs_qa_and_returns_none(self):
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            by_id = self.api.rate("rec-transient-id", "up", user_id="user-a", exchange_id="missing-exchange")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            by_record = self.api.rate("rec-transient-record", "down", user_id="user-a")

        self.assertIsNone(by_id)
        self.assertIsNone(by_record)
        ratings = [record for record in read_lines(self.log_path) if record["type"] == "rating"]
        self.assertEqual([(record["id"], record["rating"]) for record in ratings],
                         [("rec-transient-id", "up"), ("rec-transient-record", "down")])
        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertIsNone(loaded.rating)

    def test_rating_another_accounts_exchange_is_not_applied(self):
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            with self.assertRaises(RatingRejectedError):
                self.api.rate(self.exchange.record_id, "down", user_id="user-b")

        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertIsNone(loaded.rating)
        self.assertEqual(len(read_lines(self.log_path)), 1)

    def test_rating_another_accounts_exchange_by_id_is_rejected_without_qa_log(self):
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            with self.assertRaises(RatingRejectedError):
                self.api.rate(self.exchange.record_id, "down", user_id="user-b",
                              exchange_id=self.exchange.exchange_id)

        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertIsNone(loaded.rating)
        self.assertEqual(len(read_lines(self.log_path)), 1)

    def test_invalid_rating_with_user_is_rejected_without_qa_log(self):
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            with self.assertRaises(RatingRejectedError):
                self.api.rate(self.exchange.record_id, "meh", user_id="user-a")

        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertIsNone(loaded.rating)
        self.assertEqual(len(read_lines(self.log_path)), 1)

    def test_error_exchange_cannot_be_rated_through_api(self):
        chat = RecordingChat([""])
        api = make_api(stored_table_with_texts(), chat, self.conversations, log_path=self.log_path)
        first = api.ask("Câu đầu", user_id="user-a")
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            failed = api.ask("Câu sau", user_id="user-a", conversation_id=first.conversation_id)

        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            with self.assertRaises(RatingRejectedError):
                api.rate(failed.record_id, "up", user_id="user-a", exchange_id=failed.exchange_id)

        loaded = self.conversations.load_conversation("user-a", first.conversation_id).exchanges
        self.assertIsNone(loaded[1].rating)
        ratings = [record for record in read_lines(self.log_path) if record["type"] == "rating"]
        self.assertEqual(ratings, [])


class ChartApiTest(unittest.TestCase):
    def setUp(self):
        self.path = temporary_db_path()
        self.conversations = make_conversation_client(self.path)
        self.table, self.chunk = table_with_chart_chunk()
        self.api = make_api(self.table, RecordingChat(["Doanh thu [1]."]), self.conversations,
                            log_path=temporary_log_path())
        self.exchange = self.api.ask("Vẽ biểu đồ doanh thu", user_id="user-a")

    def test_loaded_exchange_keeps_chunk_snapshot_when_source_disappears(self):
        empty_api = make_api(memory_table(), RecordingChat([]), self.conversations,
                             log_path=temporary_log_path())
        self.assertEqual(list(empty_api.document_chunks("data/a.pdf")), [])

        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]

        self.assertEqual(loaded.answer.chunks[0].text, TABLE_TEXT)
        self.assertEqual(loaded.answer.chunks[0].title, "Tiêu đề")
        self.assertEqual(loaded.answer.chunks[0].element_kinds, ("table",))

    def test_chart_is_saved_updated_and_restored_without_source_document(self):
        saved = self.api.save_chart("user-a", self.exchange.exchange_id, chart_draft(self.chunk))
        loaded = self.conversations.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        self.assertEqual(loaded.charts, (saved,))

        other_table = ChartTable(labels=("Quý 1", "Quý 2"),
                                 columns=(ChartColumn("Lợi nhuận", "triệu", (10, 20)),))
        updated = self.api.save_chart(
            "user-a", self.exchange.exchange_id,
            chart_draft(self.chunk, id=saved.id, selected_columns=("Lợi nhuận",), kind="Tròn",
                        table=other_table))

        reopened = make_conversation_client(self.path)
        restored = reopened.load_conversation("user-a", self.exchange.conversation_id).exchanges[0]
        [chart] = restored.charts
        self.assertEqual(chart.id, saved.id)
        self.assertEqual(chart.id, updated.id)
        self.assertEqual(chart.kind, "Tròn")
        self.assertEqual(chart.selected_columns, ("Lợi nhuận",))
        self.assertEqual(chart.table.labels, ("Quý 1", "Quý 2"))
        self.assertEqual(chart.table.columns[0].values, (10, 20))

    def test_chart_api_is_scoped_to_the_account(self):
        draft = chart_draft(self.chunk)
        with self.assertRaises(ConversationError):
            self.api.save_chart("user-b", self.exchange.exchange_id, draft)


if __name__ == "__main__":
    unittest.main()
