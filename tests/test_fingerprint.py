import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ingestion.fingerprint import content_hash, package_versions, pipeline_files, pipeline_key
from ingestion.settings import PROJECT_ROOT

VERSIONS = {"docling": "2.0.0", "docling-core": "2.1.0"}


class TestContentHash(unittest.TestCase):
    def test_same_bytes_same_hash_and_changed_bytes_new_hash(self):
        folder = Path(tempfile.mkdtemp())
        first = folder / "a.pdf"
        second = folder / "b.pdf"
        first.write_bytes(b"noi dung")
        second.write_bytes(b"noi dung")

        self.assertEqual(content_hash(first), content_hash(second))
        second.write_bytes(b"noi dung moi")
        self.assertNotEqual(content_hash(first), content_hash(second))


class TestPipelineKey(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.code = self.folder / "chunking.py"
        self.code.write_text("MAX_CHUNK_CHARS = 1800\n")

    def key(self, digest="abc", versions=VERSIONS):
        return pipeline_key(digest, files=[self.code], versions=versions, root=self.folder)

    def test_same_inputs_same_key(self):
        self.assertEqual(self.key(), self.key())

    def test_changed_code_changes_the_key(self):
        before = self.key()
        self.code.write_text("MAX_CHUNK_CHARS = 1500\n")

        self.assertNotEqual(self.key(), before)

    def test_same_file_name_in_two_folders_counts_as_two_files(self):
        nested = self.folder / "documents" / "chunking.py"
        nested.parent.mkdir()
        nested.write_text("MAX_CHUNK_CHARS = 1800\n")

        one_file = pipeline_key("abc", files=[self.code, self.code], versions=VERSIONS, root=self.folder)
        two_files = pipeline_key("abc", files=[self.code, nested], versions=VERSIONS, root=self.folder)

        self.assertNotEqual(one_file, two_files)

    def test_new_keyword_model_changes_the_key(self):
        before = self.key()
        with mock.patch("ingestion.fingerprint.SPARSE_MODEL", "other/bm25"):
            self.assertNotEqual(self.key(), before)

    def test_new_model_or_library_changes_the_key(self):
        self.assertNotEqual(self.key(digest="other"), self.key())
        self.assertNotEqual(self.key(versions={**VERSIONS, "docling": "2.0.1"}), self.key())


class TestPipelineFiles(unittest.TestCase):
    def test_parser_modules_chunking_and_embedding_are_covered(self):
        covered = {path.relative_to(PROJECT_ROOT).as_posix() for path in pipeline_files()}
        parser_modules = {path.relative_to(PROJECT_ROOT).as_posix()
                          for path in (PROJECT_ROOT / "ingestion" / "documents").glob("*.py")}
        expected = parser_modules | {"ingestion/chunking.py", "ingestion/embedding.py", "ingestion/text_cleaning.py",
                                     "ingestion/store.py"}       # the payload layout and the keyword vectors

        self.assertEqual(expected - covered, set())


class TestPackageVersions(unittest.TestCase):
    def test_pdf_libraries_are_in_the_key(self):
        self.assertTrue({"docling", "docling-core", "docling-parse", "docling-ibm-models", "pypdfium2"}
                        <= set(package_versions()))

    def test_the_libraries_that_build_the_embed_request_are_in_the_key(self):
        self.assertTrue({"langchain-ollama", "ollama"} <= set(package_versions()))

    def test_the_keyword_vector_library_is_in_the_key(self):
        self.assertIn("fastembed", package_versions())


if __name__ == "__main__":
    unittest.main()
