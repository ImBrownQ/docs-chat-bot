import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from docling_core.types.doc import DocItemLabel, DoclingDocument

from ingestion.embedding import OllamaError
from ingestion.index import find_documents, index_file, run, source_name
from ingestion.models import ParseError
from ingestion.store import count_rows, list_sources, open_table
from tests.test_document_parser import FakeConverter
from tests.tiny_docx import write_tiny_docx

DIMENSIONS = 4


class FakeEmbedder:
    def __init__(self, failure=None):
        self.calls = 0
        self.failure = failure

    def embed(self, texts):
        self.calls += 1
        if self.failure:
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


def empty_document():
    return DoclingDocument(name="x")


class IndexTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.table = open_table(str(self.folder / "db"), dimensions=DIMENSIONS)

    def docx(self, relative_path):
        path = self.folder / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        write_tiny_docx(str(path), ["x"])
        return str(path)

    def index(self, path, converter, embedder=None):
        embedder = embedder or FakeEmbedder()
        return index_file(path, converter, embedder, self.table, root=self.folder)

    def run_quietly(self, paths, converter, embedder):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = run(paths, converter, embedder, self.table, root=self.folder)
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


if __name__ == "__main__":
    unittest.main()
