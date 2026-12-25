import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from conversations.service import ConversationService
from conversations.settings import DemoUser
from conversations.store import ConversationStore
from tests.test_conversation_service import answer_draft, make_chunk

USERS = (DemoUser("user-a", "Người A"),)


def new_service(path):
    return ConversationService(ConversationStore(path), USERS)


class ConcurrentAppendTest(unittest.TestCase):
    def test_concurrent_appends_to_one_conversation_do_not_overwrite_each_other(self):
        path = Path(tempfile.mkdtemp()) / "conversations.sqlite3"
        service = new_service(path)
        first = service.append_exchange("user-a", None, answer_draft("Câu 0"))
        workers = 6
        barrier = threading.Barrier(workers)

        def append(number):
            barrier.wait()
            return service.append_exchange(
                "user-a", first.conversation.id, answer_draft(f"Câu {number}"))

        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(append, range(1, workers + 1)))

        detail = service.load_conversation("user-a", first.conversation.id)
        self.assertEqual(len(detail.exchanges), workers + 1)
        self.assertEqual([exchange.position for exchange in detail.exchanges], list(range(workers + 1)))
        self.assertEqual({exchange.question for exchange in detail.exchanges},
                         {f"Câu {number}" for number in range(workers + 1)})
        self.assertEqual(len({result.exchange.id for result in results}), workers)
        self.assertEqual(len({exchange.record_id for exchange in detail.exchanges}), workers + 1)


class TransactionRollbackTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "conversations.sqlite3"
        self.service = new_service(self.path)

    def fail_chunk_insert(self):
        with ConversationStore(self.path).connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_chunks BEFORE INSERT ON exchange_chunks "
                "BEGIN SELECT RAISE(ABORT, 'chunk insert failed'); END")

    def count_rows(self, table):
        with ConversationStore(self.path).connection() as connection:
            return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_failure_while_saving_chunks_rolls_back_new_conversation_and_exchange(self):
        self.fail_chunk_insert()

        with self.assertRaises(sqlite3.IntegrityError):
            self.service.append_exchange("user-a", None, answer_draft("Câu hỏi"))

        self.assertEqual(self.count_rows("conversations"), 0)
        self.assertEqual(self.count_rows("exchanges"), 0)
        self.assertEqual(self.count_rows("exchange_chunks"), 0)

    def test_failure_while_saving_chunks_rolls_back_exchange_and_conversation_touch(self):
        first = self.service.append_exchange("user-a", None, answer_draft("Câu hỏi đầu"))
        before = self.service.load_conversation("user-a", first.conversation.id).conversation
        self.fail_chunk_insert()

        with self.assertRaises(sqlite3.IntegrityError):
            self.service.append_exchange("user-a", first.conversation.id, answer_draft("Câu sau"))

        after = self.service.load_conversation("user-a", first.conversation.id)
        self.assertEqual(len(after.exchanges), 1)
        self.assertEqual(after.conversation.updated_at, before.updated_at)
        self.assertEqual(self.count_rows("exchange_chunks"), 1)

    def test_failure_while_saving_chart_table_chunks_rolls_back_exchange(self):
        first = self.service.append_exchange("user-a", None, answer_draft("Câu hỏi đầu"))
        table_chunk = make_chunk(
            1, "| Mục | Số |\n|---|---|\n| A | 1 |", element_kinds=("table",),
            table_id="data/a.pdf#table-1")
        with ConversationStore(self.path).connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_table_chunks BEFORE INSERT ON exchange_chunks "
                "WHEN NEW.role = 'chart_table' BEGIN SELECT RAISE(ABORT, 'chart table chunk failed'); END")

        with self.assertRaises(sqlite3.IntegrityError):
            self.service.append_exchange(
                "user-a", first.conversation.id,
                answer_draft("Vẽ biểu đồ", table_chunks=(table_chunk,)))

        detail = self.service.load_conversation("user-a", first.conversation.id)
        self.assertEqual(len(detail.exchanges), 1)
        self.assertEqual(detail.exchanges[0].table_chunks, ())
        self.assertEqual(self.count_rows("exchange_chunks"), 1)

    def test_failure_is_not_retried_in_an_endless_loop(self):
        self.fail_chunk_insert()
        started = threading.Event()

        def run():
            started.set()
            with self.assertRaises(sqlite3.IntegrityError):
                self.service.append_exchange("user-a", None, answer_draft("Hỏi"))

        thread = threading.Thread(target=run)
        thread.start()
        thread.join(timeout=2)

        self.assertTrue(started.is_set())
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
