import os
import tempfile
import unittest

from docling_core.types.doc import DoclingDocument

from eval.parsers import ALL_SUFFIXES, INGESTION, LOCAL_PARSERS, library_parser, parse_ingestion_file
from tests.test_document_parser import FakeConverter
from tests.tiny_pdf import write_tiny_pdf


class TestParsers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "a.pdf")
        write_tiny_pdf(self.path, ["Hoa don dich vu"])

    def test_project_parser_is_the_default_for_every_format(self):
        self.assertEqual(INGESTION.suffixes, ALL_SUFFIXES)
        self.assertEqual(LOCAL_PARSERS, (INGESTION,))

    def test_project_parser_reports_units(self):
        document = DoclingDocument(name="x")
        document.add_title("Hoa don")
        output = parse_ingestion_file(self.path, FakeConverter(document))
        self.assertEqual((output.units, output.error), (["Hoa don"], ""))

    def test_project_parser_records_failures(self):
        output = parse_ingestion_file(self.path, FakeConverter(failure=RuntimeError("broken")))
        self.assertEqual(output.units, [])
        self.assertIn("broken", output.error)

    def test_missing_interpreter_is_not_silently_empty(self):
        parser = library_parser("x", "/no/such/python", "docling", (".pdf",))
        with self.assertRaises(FileNotFoundError):
            parser.parse_files([self.path])


if __name__ == "__main__":
    unittest.main()
