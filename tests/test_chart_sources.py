import dataclasses
import unittest

from ingestion.store import replace_source
from retrieval.retriever import chunk_to_document
from tests.conversation_fixtures import (
    RecordingChat,
    make_api,
    make_conversation_client,
    temporary_db_path,
)
from tests.store_fakes import memory_table, vector_at_rank
from tests.test_ask import temporary_log_path
from tests.test_conversation_service import make_answer, make_chunk
from tests.test_qa_log import read_lines
from ui.services.api_client import ApiClient
from ui.services.chart_sources import TABLE_KIND, asks_for_chart, chart_table_chunks


def table_chunk(index, table_id, part, text, source="data/a.pdf"):
    chunk = make_chunk(index, text, element_kinds=(TABLE_KIND,), table_id=table_id, table_part=part)
    return dataclasses.replace(chunk, chunk_id=f"{source}#{index}", source=source)


def prose_chunk(index, text="Đoạn văn.", source="data/a.pdf"):
    chunk = make_chunk(index, text, element_kinds=("paragraph",))
    return dataclasses.replace(chunk, chunk_id=f"{source}#{index}", source=source)


class ChartTableChunksTest(unittest.TestCase):
    def test_chart_question_loads_every_table_of_retrieved_sources_in_reading_order(self):
        prose = prose_chunk(0)
        table_one = table_chunk(1, "data/a.pdf#table-1", 0, "| A | B |\n|---|---|\n| 1 | 2 |")
        table_two = table_chunk(2, "data/a.pdf#table-2", 0, "| C | D |\n|---|---|\n| 3 | 4 |")
        answer = make_answer(chunks=(prose,))
        calls = []

        def load_chunks(source):
            calls.append(source)
            return (table_one, prose, table_two)

        result = chart_table_chunks("Vẽ biểu đồ doanh thu", answer, load_chunks)

        self.assertTrue(asks_for_chart("Vẽ BIỂU ĐỒ doanh thu"))
        self.assertEqual(result, (table_one, table_two))
        self.assertEqual(calls, ["data/a.pdf"])

    def test_cited_table_collects_every_part_without_other_tables(self):
        part_one = table_chunk(0, "data/a.pdf#table-1", 0, "| A | B |\n|---|---|\n| 1 | 2 |")
        part_two = table_chunk(1, "data/a.pdf#table-1", 1, "| A | B |\n|---|---|\n| 3 | 4 |")
        other_table = table_chunk(2, "data/a.pdf#table-2", 0, "| C | D |\n|---|---|\n| 5 | 6 |")
        answer = make_answer(chunks=(part_one,), citations=((1, part_one),))

        def load_chunks(source):
            self.assertEqual(source, "data/a.pdf")
            return (part_one, part_two, other_table)

        result = chart_table_chunks("Bảng này nói gì?", answer, load_chunks)

        self.assertEqual(result, (part_one, part_two))

    def test_no_table_cited_returns_empty_without_loading_chunks(self):
        prose = prose_chunk(0)
        answer = make_answer(chunks=(prose,), citations=((1, prose),))

        def load_chunks(source):
            raise AssertionError("load_chunks must not be called when no table is cited")

        self.assertEqual(chart_table_chunks("Đoạn văn nói gì?", answer, load_chunks), ())

    def test_empty_loaded_chunks_fall_back_to_retrieved_table_parts(self):
        part_one = table_chunk(0, "data/a.pdf#table-1", 0, "| A | B |\n|---|---|\n| 1 | 2 |")
        part_two = table_chunk(1, "data/a.pdf#table-1", 1, "| A | B |\n|---|---|\n| 3 | 4 |")
        answer = make_answer(chunks=(part_one, part_two), citations=((1, part_two),))

        result = chart_table_chunks("Bảng số liệu?", answer, lambda source: [])

        self.assertEqual(result, (part_one, part_two))

    def test_chart_question_with_prose_retrieval_can_load_source_tables(self):
        prose = prose_chunk(0)
        table = table_chunk(1, "data/a.pdf#table-1", 0, "| A | B |\n|---|---|\n| 1 | 2 |")
        answer = make_answer(chunks=(prose,))

        result = chart_table_chunks("Vẽ đồ thị", answer, lambda source: (prose, table))

        self.assertEqual(result, (table,))

    def test_uncited_table_metadata_without_table_id_is_its_own_chunk(self):
        table = dataclasses.replace(
            table_chunk(0, "", 0, "| A | B |\n|---|---|\n| 1 | 2 |"), table_id=None, table_part=None)
        answer = make_answer(chunks=(table,), citations=((1, table),))

        def load_chunks(source):
            raise AssertionError("a chunk without table_id needs no source loading")

        self.assertEqual(chart_table_chunks("Bảng này?", answer, load_chunks), (table,))


class FixedRetriever:
    def __init__(self, chunks):
        self.chunks = tuple(chunks)
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return [chunk_to_document(chunk) for chunk in self.chunks]


class AskCapturesTableChunksTest(unittest.TestCase):
    def build(self, retrieved, chunks, replies=None):
        table = memory_table()
        replace_source(table, list(chunks), [vector_at_rank(index) for index in range(len(chunks))])
        chat = RecordingChat(list(replies or ["Nội dung [1]."]))
        retriever = FixedRetriever(retrieved)
        conversations = make_conversation_client(temporary_db_path())
        log_path = temporary_log_path()
        api = make_api(table, chat, conversations, retriever=retriever, log_path=log_path)
        return api, conversations, log_path

    def test_cited_table_captures_every_part_when_retrieval_only_returns_one(self):
        part_one = table_chunk(0, "data/a.pdf#table-1", 0, "| A | B |\n|---|---|\n| 1 | 2 |")
        part_two = table_chunk(1, "data/a.pdf#table-1", 1, "| A | B |\n|---|---|\n| 3 | 4 |")
        other = table_chunk(2, "data/a.pdf#table-2", 0, "| C | D |\n|---|---|\n| 5 | 6 |")
        api, conversations, log_path = self.build([part_one], [part_one, part_two, other])

        exchange = api.ask("Bảng này nói gì?", user_id="user-a")

        loaded = conversations.load_conversation("user-a", exchange.conversation_id).exchanges[0]
        self.assertEqual(loaded.table_chunks, (part_one, part_two))
        self.assertEqual(loaded.answer.chunks, (part_one,))
        self.assertNotIn("table_chunks", str(read_lines(log_path)[0]))

    def test_chart_question_captures_all_tables_of_retrieved_source(self):
        prose = prose_chunk(0)
        first = table_chunk(1, "data/a.pdf#table-1", 0, "| A | B |\n|---|---|\n| 1 | 2 |")
        second = table_chunk(2, "data/a.pdf#table-2", 0, "| C | D |\n|---|---|\n| 3 | 4 |")
        api, conversations, _log_path = self.build([prose], [prose, first, second])

        exchange = api.ask("Vẽ biểu đồ", user_id="user-a")

        loaded = conversations.load_conversation("user-a", exchange.conversation_id).exchanges[0]
        self.assertEqual(loaded.table_chunks, (first, second))
        self.assertEqual(loaded.answer.chunks, (prose,))

    def test_summary_uses_same_capture_and_keeps_answer_when_capture_fails(self):
        part_one = table_chunk(0, "data/a.pdf#table-1", 0, "| A | B |\n|---|---|\n| 1 | 2 |")
        part_two = table_chunk(1, "data/a.pdf#table-1", 1, "| A | B |\n|---|---|\n| 3 | 4 |")
        api, conversations, _log_path = self.build([], [part_one, part_two], replies=["Tóm tắt [1]."])

        summary = api.summarize("data/a.pdf", user_id="user-a")
        loaded = conversations.load_conversation("user-a", summary.conversation_id).exchanges[0]

        self.assertEqual(loaded.answer.text, "Tóm tắt [1].")
        self.assertEqual(loaded.table_chunks, (part_one, part_two))

        api2, conversations2, _log_path2 = self.build([part_one], [part_one], replies=["Vẫn trả lời [1]."])

        class BrokenChunkApi(ApiClient):
            def document_chunks(self, source):
                raise RuntimeError("unexpected chunk loading failure")

        broken = BrokenChunkApi(
            table=api2.table, files_table=api2.files_table, retriever=api2.retriever,
            chat=api2.chat, log_path=api2.log_path, conversations=api2.conversations)
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            answer = broken.ask("Có bảng không?", user_id="user-a")

        self.assertEqual(answer.answer.text, "Vẫn trả lời [1].")
        loaded2 = conversations2.load_conversation("user-a", answer.conversation_id).exchanges[0]
        self.assertEqual(loaded2.table_chunks, ())


if __name__ == "__main__":
    unittest.main()
