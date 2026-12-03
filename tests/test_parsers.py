import os
import sys
import tempfile
import unittest

import pymupdf

from eval.parsers import OWN, PYMUPDF4LLM, library_parser


class TestParsers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "a.pdf")
        document = pymupdf.open()
        document.new_page().insert_text((50, 100), "Hoa don dich vu")
        document.save(self.path)
        document.close()

    def test_own_parser_reports_units_and_time(self):
        output = OWN.parse_files([self.path])[self.path]
        self.assertEqual(output.units, ["Hoa don dich vu"])
        self.assertGreaterEqual(output.seconds, 0)
        self.assertEqual(output.error, "")

    def test_pymupdf4llm_is_not_loaded_into_this_process(self):
        # importing it changes how pymupdf measures lines, which would distort the comparison
        output = PYMUPDF4LLM.parse_files([self.path])[self.path]
        self.assertIn("Hoa don dich vu", " ".join(output.units))
        self.assertNotIn("pymupdf4llm", sys.modules)

    def test_a_failing_file_is_recorded_not_raised(self):
        missing = self.path + ".missing.pdf"
        output = PYMUPDF4LLM.parse_files([missing])[missing]
        self.assertEqual(output.units, [])
        self.assertTrue(output.error)

    def test_missing_interpreter_is_not_silently_empty(self):
        parser = library_parser("x", "/no/such/python", "pymupdf4llm", (".pdf",))
        with self.assertRaises(FileNotFoundError):
            parser.parse_files([self.path])


if __name__ == "__main__":
    unittest.main()
