import unittest

from ingestion.file_status import (
    FileStatus,
    cached_status,
    files_to_check,
    load_statuses,
    open_files,
    payload_to_status,
    save_status,
)
from tests.store_fakes import memory_client


def make_status(source="data/a.pdf", status="ok", content_hash="h1", key="k1", reason="", kind="",
                kind_chosen=False):
    return FileStatus(source=source, status=status, reason=reason, warnings=("trang 2 mờ",),
                      chunk_count=3, in_store=True, content_hash=content_hash, pipeline_key=key,
                      indexed_at="2026-12-17T10:00:00+07:00", kind=kind, kind_chosen=kind_chosen)


class FileStatusTestCase(unittest.TestCase):
    def setUp(self):
        self.client = memory_client()
        self.table = open_files(self.client)


class TestSaveStatus(FileStatusTestCase):
    def test_saved_status_reads_back(self):
        save_status(self.table, make_status())

        self.assertEqual(load_statuses(self.table), [make_status()])

    def test_saving_again_replaces_the_row(self):
        save_status(self.table, make_status(status="ok"))
        save_status(self.table, make_status(status="parse_error", reason="hỏng"))

        [status] = load_statuses(self.table)
        self.assertEqual((status.status, status.reason), ("parse_error", "hỏng"))

    def test_reopening_keeps_rows(self):
        save_status(self.table, make_status())

        self.assertEqual(len(load_statuses(open_files(self.client))), 1)

    def test_kind_is_saved_and_read_back(self):
        save_status(self.table, make_status(kind="Hợp đồng", kind_chosen=True))

        status = load_statuses(self.table)[0]
        self.assertEqual((status.kind, status.kind_chosen), ("Hợp đồng", True))

    def test_row_from_before_kinds_reads_as_no_kind(self):
        payload = {"source": "data/a.pdf", "status": "ok", "reason": "", "warnings": [], "chunk_count": 1,
                   "in_store": True, "content_hash": "h1", "pipeline_key": "k1",
                   "indexed_at": "2026-12-17T10:00:00+07:00"}

        status = payload_to_status(payload)
        self.assertEqual((status.kind, status.kind_chosen), ("", False))

    def test_source_with_quote(self):
        save_status(self.table, make_status(source="data/o'neil.pdf"))
        save_status(self.table, make_status(source="data/o'neil.pdf"))

        self.assertEqual(len(load_statuses(self.table)), 1)


class TestCachedStatus(FileStatusTestCase):
    def test_same_content_and_pipeline_is_cached(self):
        save_status(self.table, make_status())

        self.assertEqual(cached_status(self.table, "data/a.pdf", "h1", "k1"), make_status())

    def test_success_with_warnings_is_cached(self):
        save_status(self.table, make_status(status="warning"))

        self.assertIsNotNone(cached_status(self.table, "data/a.pdf", "h1", "k1"))

    def test_changed_content_or_pipeline_is_not_cached(self):
        save_status(self.table, make_status())

        self.assertIsNone(cached_status(self.table, "data/a.pdf", "h2", "k1"))
        self.assertIsNone(cached_status(self.table, "data/a.pdf", "h1", "k2"))

    def test_failure_is_never_cached(self):
        save_status(self.table, make_status(status="no_text"))

        self.assertIsNone(cached_status(self.table, "data/a.pdf", "h1", "k1"))

    def test_unreadable_file_is_never_cached(self):
        save_status(self.table, make_status(content_hash=""))

        self.assertIsNone(cached_status(self.table, "data/a.pdf", "", "k1"))

    def test_unknown_file_is_not_cached(self):
        self.assertIsNone(cached_status(self.table, "data/b.pdf", "h1", "k1"))


class TestManyFiles(FileStatusTestCase):
    def test_load_reads_past_one_page(self):
        for index in range(1005):
            save_status(self.table, make_status(source=f"data/{index:04}.pdf"))

        self.assertEqual(len(load_statuses(self.table)), 1005)


class TestFilesToCheck(FileStatusTestCase):
    def test_lists_everything_but_ok_sorted_by_source(self):
        save_status(self.table, make_status(source="data/c.pdf", status="no_text"))
        save_status(self.table, make_status(source="data/a.pdf", status="ok"))
        save_status(self.table, make_status(source="data/b.pdf", status="warning"))

        sources = [status.source for status in files_to_check(self.table)]

        self.assertEqual(sources, ["data/b.pdf", "data/c.pdf"])

    def test_unknown_file_before_any_save(self):
        self.assertIsNone(cached_status(open_files(memory_client()), "data/a.pdf", "h1", "k1"))

    def test_new_collection_has_nothing_to_check(self):
        self.assertEqual(files_to_check(self.table), [])


if __name__ == "__main__":
    unittest.main()
