import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx
from docling_core.types.doc import DocItemLabel, DoclingDocument
from qdrant_client import models

from ingestion.document_kind import CONTRACT, LEGAL, OTHER, PRICE_LIST
from ingestion.file_status import load_statuses
from ingestion.index import IndexJob, IndexResult, find_documents, index_file, main, parse_arguments, run
from ingestion.indexing import source_name, status_of
from ingestion.models import ParseError
from ingestion.ollama import OllamaError
from ingestion.store import count_rows, list_sources, source_condition
from tests.store_fakes import memory_files_table, memory_table, unreachable_store
from tests.test_document_parser import FakeConverter
from tests.tiny_docx import write_tiny_docx

DIMENSIONS = 4


class FakeEmbedder:
    """The part of LangChain's Embeddings interface indexing uses."""
    model = "fake-embed"

    def __init__(self, failure=None, fail_on_call=1):
        """With a failure, raises it from call number fail_on_call on."""
        self.calls = 0
        self.failure = failure
        self.fail_on_call = fail_on_call

    def embed_documents(self, texts):
        self.calls += 1
        if self.failure and self.calls >= self.fail_on_call:
            raise self.failure
        return [[0.1] * DIMENSIONS for _text in texts]


class CountingConverter(FakeConverter):
    """Fails on the files named in failures, counts every file it is asked to convert."""
    def __init__(self, document=None, failures=None):
        super().__init__(document)
        self.failures = failures or {}
        self.converted = []

    def convert(self, path):
        self.converted.append(Path(path).name)
        failure = self.failures.get(Path(path).name)
        if failure:
            raise failure
        return super().convert(path)


def two_section_document():
    document = DoclingDocument(name="x")
    document.add_heading("Mục 1", level=1)
    document.add_text(label=DocItemLabel.TEXT, text="nội dung một")
    document.add_heading("Mục 2", level=1)
    document.add_text(label=DocItemLabel.TEXT, text="nội dung hai")
    return document


def titled_document(title, text="nội dung"):
    document = DoclingDocument(name="x")
    document.add_heading(title, level=1)
    document.add_text(label=DocItemLabel.TEXT, text=text)
    return document


def empty_document():
    return DoclingDocument(name="x")


class IndexTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.table = memory_table()
        self.files_table = memory_files_table()

    def docx(self, relative_path, text="x"):
        path = self.folder / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        write_tiny_docx(str(path), [text])
        return str(path)

    def statuses(self):
        return {status.source: status for status in load_statuses(self.files_table)}

    def index(self, path, converter, embedder=None):
        embedder = embedder or FakeEmbedder()
        return index_file(path, converter, embedder, self.table, root=self.folder)

    def run_quietly(self, paths, converter, embedder, key="k1", force=False, kind=None):
        output = io.StringIO()
        job = IndexJob(converter, embedder, self.table, self.files_table, key, force=force, root=self.folder, kind=kind)
        with contextlib.redirect_stdout(output):
            exit_code = run(paths, job)
        return exit_code, output.getvalue()


class TestFindDocuments(IndexTestCase):
    def test_find_documents_recurses_into_subfolders(self):
        first = self.docx("x/a.docx")
        second = self.docx("x/sub/b.docx")
        (self.folder / "x" / "c.txt").write_text("không nạp")
        self.assertEqual(find_documents([str(self.folder / "x")]), [first, second])

    def test_suffix_is_matched_case_insensitively(self):
        path = self.docx("x/A.DOCX")
        self.assertEqual(find_documents([str(self.folder / "x")]), [path])

    def test_file_argument_is_kept_as_given(self):
        path = str(self.folder / "ghi_chu.txt")
        self.assertEqual(find_documents([path]), [path])


class TestSourceName(IndexTestCase):
    def test_spellings_of_one_file_give_one_name(self):
        path = self.docx("data/a.docx")
        detour = os.path.join(str(self.folder), "data", "..", "data", "a.docx")
        self.assertEqual(source_name(path, self.folder), "data/a.docx")
        self.assertEqual(source_name(detour, self.folder), "data/a.docx")

    def test_file_outside_root_keeps_absolute_path(self):
        outside = Path(tempfile.gettempdir()).resolve() / "ngoai.docx"
        self.assertEqual(source_name(str(outside), self.folder / "data"), str(outside))


class TestIndexFile(IndexTestCase):
    def test_index_file_stores_chunks(self):
        result = self.index(self.docx("a.docx"), FakeConverter(two_section_document()))
        self.assertEqual(result.chunk_count, 2)
        self.assertEqual(count_rows(self.table), 2)

    def test_chunks_are_stored_under_the_normalized_name(self):
        self.index(self.docx("data/a.docx"), FakeConverter(two_section_document()))
        self.assertEqual(list_sources(self.table), ["data/a.docx"])

    def test_two_spellings_do_not_duplicate(self):
        path = self.docx("data/a.docx")
        detour = os.path.join(str(self.folder), "data", "..", "data", "a.docx")
        self.index(path, FakeConverter(two_section_document()))
        self.index(detour, FakeConverter(two_section_document()))
        self.assertEqual(count_rows(self.table), 2)

    def test_document_without_text_stores_nothing(self):
        embedder = FakeEmbedder()
        result = self.index(self.docx("a.docx"), FakeConverter(empty_document()), embedder)
        self.assertEqual(result.chunk_count, 0)
        self.assertEqual(embedder.calls, 0)
        self.assertEqual(count_rows(self.table), 0)


class TestRun(IndexTestCase):
    def test_all_files_indexed_exit_0(self):
        paths = [self.docx("a.docx"), self.docx("b.docx")]
        exit_code, output = self.run_quietly(paths, FakeConverter(two_section_document()), FakeEmbedder())
        self.assertEqual(exit_code, 0)
        self.assertIn("a.docx: 2 chunk", output)
        self.assertEqual(count_rows(self.table), 4)

    def test_main_continues_after_parse_error(self):
        paths = [self.docx("a.docx"), self.docx("b.docx")]
        converter = CountingConverter(two_section_document(), failures={"a.docx": ParseError("a.docx: hỏng")})
        exit_code, output = self.run_quietly(paths, converter, FakeEmbedder())
        self.assertEqual(exit_code, 2)
        self.assertIn("!!! ", output)
        self.assertIn("a.docx: hỏng", output)
        self.assertEqual(list_sources(self.table), ["b.docx"])

    def test_parse_error_names_the_file_like_a_success_line(self):
        converter = CountingConverter(failures={"a.docx": RuntimeError("hỏng")})
        exit_code, output = self.run_quietly([self.docx("data/a.docx")], converter, FakeEmbedder())
        self.assertIn("!!! data/a.docx: hỏng", output)
        self.assertNotIn(str(self.folder), output)

    def test_summary_counts_files_chunks_and_failures(self):
        paths = [self.docx("a.docx"), self.docx("b.docx")]
        converter = CountingConverter(two_section_document(), failures={"a.docx": RuntimeError("hỏng")})
        exit_code, output = self.run_quietly(paths, converter, FakeEmbedder())
        self.assertIn("Done: 2 files, 2 chunks stored, failed: 1", output)

    def test_file_without_text_keeps_previous_rows(self):
        path = self.docx("a.docx")
        self.index(path, FakeConverter(two_section_document()))
        exit_code, output = self.run_quietly([path], FakeConverter(empty_document()), FakeEmbedder())
        self.assertEqual(exit_code, 2)
        self.assertIn("!!! a.docx", output)
        self.assertEqual(count_rows(self.table), 2)

    def test_warnings_are_printed(self):
        exit_code, output = self.run_quietly([self.docx("a.docx")], FakeConverter(empty_document()),
                                             FakeEmbedder())
        self.assertIn("no text was extracted", output)

    def test_ollama_error_stops_with_exit_1(self):
        paths = [self.docx("a.docx"), self.docx("b.docx")]
        converter = CountingConverter(two_section_document())
        embedder = FakeEmbedder(failure=OllamaError("Không kết nối được Ollama.", hint="ollama serve"))
        exit_code, output = self.run_quietly(paths, converter, embedder)
        self.assertEqual(exit_code, 1)
        self.assertIn("!!! Không kết nối được Ollama.\nCách sửa: ollama serve", output)
        self.assertEqual(converter.converted, ["a.docx"])

    def test_ollama_error_without_hint_prints_no_fix_line(self):
        embedder = FakeEmbedder(failure=OllamaError("Ollama báo lỗi 500: out of memory"))
        exit_code, output = self.run_quietly([self.docx("a.docx")], CountingConverter(two_section_document()), embedder)
        self.assertEqual(exit_code, 1)
        self.assertNotIn("Cách sửa", output)


    def test_qdrant_down_stops_the_run_with_the_fix(self):
        self.table, self.files_table = unreachable_store()
        converter = CountingConverter(two_section_document())

        exit_code, output = self.run_quietly([self.docx("a.docx"), self.docx("b.docx")], converter, FakeEmbedder())

        self.assertEqual(exit_code, 1)
        self.assertIn("Không kết nối được Qdrant.", output)
        self.assertIn("Cách sửa: docker compose up -d qdrant", output)
        self.assertEqual(converter.converted, [])       # the cache check reads Qdrant first


class TestStatusOf(unittest.TestCase):
    def test_chunks_without_warnings_is_ok(self):
        self.assertEqual(status_of(IndexResult("a.docx", 2, ())), "ok")

    def test_chunks_with_warnings_is_warning(self):
        self.assertEqual(status_of(IndexResult("a.docx", 2, ("trang 2 mờ",))), "warning")

    def test_no_chunks_is_no_text(self):
        self.assertEqual(status_of(IndexResult("a.docx", 0, ("no text was extracted",))), "no_text")


class TestFileStatusRecorded(IndexTestCase):
    def test_indexed_file_is_recorded_with_its_fingerprint(self):
        self.run_quietly([self.docx("a.docx")], FakeConverter(two_section_document()), FakeEmbedder())

        status = self.statuses()["a.docx"]
        self.assertEqual((status.status, status.chunk_count, status.in_store), ("ok", 2, True))
        self.assertEqual(status.pipeline_key, "k1")
        self.assertEqual(len(status.content_hash), 64)

    def test_indexed_file_records_its_guessed_kind(self):
        self.run_quietly([self.docx("hop_dong.docx")], FakeConverter(two_section_document()), FakeEmbedder())

        self.assertEqual(self.statuses()["hop_dong.docx"].kind, CONTRACT)

    def test_explicit_kind_is_saved_instead_of_the_guess(self):
        self.run_quietly([self.docx("a.docx")], FakeConverter(two_section_document()), FakeEmbedder(),
                         kind=PRICE_LIST)

        self.assertEqual(self.statuses()["a.docx"].kind, PRICE_LIST)

    def test_parse_error_of_a_new_file_is_recorded_not_in_store(self):
        converter = CountingConverter(failures={"a.docx": ParseError("hỏng")})     # the parser adds the name

        self.run_quietly([self.docx("a.docx")], converter, FakeEmbedder())

        status = self.statuses()["a.docx"]
        self.assertEqual((status.status, status.reason, status.in_store), ("parse_error", "a.docx: hỏng", False))
        self.assertEqual((status.content_hash, status.pipeline_key), ("", ""))

    def test_file_without_text_keeps_old_rows_and_says_so(self):
        path = self.docx("a.docx")
        self.run_quietly([path], FakeConverter(two_section_document()), FakeEmbedder())

        self.run_quietly([path], FakeConverter(empty_document()), FakeEmbedder(), force=True)

        status = self.statuses()["a.docx"]
        self.assertEqual((status.status, status.in_store), ("no_text", True))
        self.assertIn("no text was extracted", " ".join(status.warnings))

    def test_missing_file_is_recorded_as_parse_error(self):
        self.run_quietly([str(self.folder / "khong_co.docx")], FakeConverter(two_section_document()),
                         FakeEmbedder())

        self.assertEqual(self.statuses()["khong_co.docx"].status, "parse_error")


class TestCache(IndexTestCase):
    def test_unchanged_file_is_skipped(self):
        path = self.docx("a.docx")
        converter = CountingConverter(two_section_document())
        embedder = FakeEmbedder()
        self.run_quietly([path], converter, embedder)

        exit_code, output = self.run_quietly([path], converter, embedder)

        self.assertEqual(exit_code, 0)
        self.assertEqual(converter.converted, ["a.docx"])
        self.assertEqual(embedder.calls, 1)
        self.assertIn("= a.docx: không đổi, bỏ qua", output)
        self.assertIn("skipped: 1", output)
        self.assertEqual(count_rows(self.table), 2)

    def test_changed_kind_is_indexed_again(self):
        path = self.docx("a.docx")
        converter = CountingConverter(two_section_document())
        self.run_quietly([path], converter, FakeEmbedder(), kind=LEGAL)

        self.run_quietly([path], converter, FakeEmbedder(), kind=LEGAL)
        self.run_quietly([path], converter, FakeEmbedder(), kind=CONTRACT)

        self.assertEqual(converter.converted, ["a.docx", "a.docx"])
        self.assertEqual(self.statuses()["a.docx"].kind, CONTRACT)

    def test_changed_content_is_indexed_again(self):
        converter = CountingConverter(two_section_document())
        self.run_quietly([self.docx("a.docx", text="một")], converter, FakeEmbedder())

        self.run_quietly([self.docx("a.docx", text="hai")], converter, FakeEmbedder())

        self.assertEqual(converter.converted, ["a.docx", "a.docx"])

    def test_changed_pipeline_is_indexed_again(self):
        path = self.docx("a.docx")
        converter = CountingConverter(two_section_document())
        self.run_quietly([path], converter, FakeEmbedder(), key="k1")

        self.run_quietly([path], converter, FakeEmbedder(), key="k2")

        self.assertEqual(converter.converted, ["a.docx", "a.docx"])

    def test_failed_file_is_tried_again(self):
        path = self.docx("a.docx")
        converter = CountingConverter(two_section_document(), failures={"a.docx": ParseError("a.docx: hỏng")})
        self.run_quietly([path], converter, FakeEmbedder())

        self.run_quietly([path], converter, FakeEmbedder())

        self.assertEqual(converter.converted, ["a.docx", "a.docx"])

    def test_force_indexes_unchanged_files(self):
        path = self.docx("a.docx")
        converter = CountingConverter(two_section_document())
        self.run_quietly([path], converter, FakeEmbedder())

        self.run_quietly([path], converter, FakeEmbedder(), force=True)

        self.assertEqual(converter.converted, ["a.docx", "a.docx"])

    def test_file_whose_chunks_are_gone_is_indexed_again(self):
        path = self.docx("a.docx")
        converter = CountingConverter(two_section_document())
        self.run_quietly([path], converter, FakeEmbedder())
        stored = models.Filter(must=[source_condition("a.docx")])        # e.g. deleted by hand in Qdrant
        self.table.client.delete(self.table.name, points_selector=models.FilterSelector(filter=stored))

        self.run_quietly([path], converter, FakeEmbedder())

        self.assertEqual(converter.converted, ["a.docx", "a.docx"])
        self.assertEqual(count_rows(self.table), 2)

    def test_chunks_stored_without_a_status_row_are_indexed_again(self):
        path = self.docx("a.docx")
        self.index(path, FakeConverter(two_section_document()))     # as if the run died before the status
        converter = CountingConverter(two_section_document())

        self.run_quietly([path], converter, FakeEmbedder())

        self.assertEqual(converter.converted, ["a.docx"])


def refuse_connection(request):
    raise httpx.ConnectError("refused")


class TestMain(unittest.TestCase):
    def test_force_and_paths_are_parsed(self):
        options = parse_arguments(["--force", "a.pdf", "b"])

        self.assertTrue(options.force)
        self.assertEqual(options.paths, ["a.pdf", "b"])

    def test_no_arguments_means_no_force_and_the_default_folder(self):
        options = parse_arguments([])

        self.assertFalse(options.force)
        self.assertEqual(options.paths, [])

    def test_ollama_down_stops_before_building_the_converter(self):
        down = httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(refuse_connection))
        output = io.StringIO()
        with mock.patch("ingestion.index.ollama_client", return_value=down), \
                mock.patch("ingestion.index.build_converter") as build_converter, \
                contextlib.redirect_stdout(output):
            exit_code = main([str(Path(tempfile.mkdtemp()))])

        self.assertEqual(exit_code, 1)
        build_converter.assert_not_called()
        self.assertIn("Cách sửa: ollama serve", output.getvalue())


if __name__ == "__main__":
    unittest.main()


class TestSavedKind(IndexTestCase):
    def test_reindexing_without_an_explicit_kind_keeps_the_saved_kind(self):
        path = self.docx("a.docx")
        converter = CountingConverter(two_section_document())
        self.run_quietly([path], converter, FakeEmbedder(), kind=LEGAL)

        self.docx("a.docx", text="nội dung mới")
        self.run_quietly([path], converter, FakeEmbedder())

        self.assertEqual(self.statuses()["a.docx"].kind, LEGAL)

    def test_parse_error_also_keeps_the_saved_kind(self):
        path = self.docx("a.docx")
        self.run_quietly([path], CountingConverter(two_section_document()), FakeEmbedder(), kind=LEGAL)
        failing = CountingConverter(two_section_document(), failures={"a.docx": ParseError("hỏng")})

        self.run_quietly([path], failing, FakeEmbedder())

        self.assertEqual(self.statuses()["a.docx"].kind, LEGAL)

    def test_guessed_kind_after_a_failed_parse_is_replaced_by_the_new_guess(self):
        path = self.docx("a.docx")
        failing = CountingConverter(two_section_document(), failures={"a.docx": ParseError("hỏng")})
        self.run_quietly([path], failing, FakeEmbedder())
        self.assertEqual(self.statuses()["a.docx"].kind, OTHER)

        self.run_quietly([path], FakeConverter(titled_document("Hợp đồng thuê nhà")), FakeEmbedder())

        self.assertEqual(self.statuses()["a.docx"].kind, CONTRACT)

    def test_guessed_kind_is_guessed_again_when_the_title_changes(self):
        path = self.docx("a.docx")
        self.run_quietly([path], FakeConverter(titled_document("Hợp đồng thuê nhà", "một")), FakeEmbedder())
        self.assertEqual(self.statuses()["a.docx"].kind, CONTRACT)

        self.docx("a.docx", text="hai")
        self.run_quietly([path], FakeConverter(titled_document("Bảng giá căn hộ", "hai")), FakeEmbedder())

        self.assertEqual(self.statuses()["a.docx"].kind, PRICE_LIST)

    def test_chosen_kind_is_not_replaced_by_a_new_guess(self):
        path = self.docx("a.docx")
        self.run_quietly([path], FakeConverter(titled_document("Hợp đồng thuê nhà", "một")), FakeEmbedder(),
                         kind=PRICE_LIST)

        self.docx("a.docx", text="hai")
        self.run_quietly([path], FakeConverter(titled_document("Bảng giá căn hộ", "hai")), FakeEmbedder())

        self.assertEqual(self.statuses()["a.docx"].kind, PRICE_LIST)

    def test_explicit_kind_equal_to_the_guess_is_marked_chosen(self):
        path = self.docx("a.docx")
        self.run_quietly([path], FakeConverter(titled_document("Hợp đồng thuê nhà", "một")), FakeEmbedder())

        self.run_quietly([path], FakeConverter(titled_document("Hợp đồng thuê nhà", "một")), FakeEmbedder(),
                         kind=CONTRACT)

        status = self.statuses()["a.docx"]
        self.assertEqual((status.kind, status.kind_chosen), (CONTRACT, True))
