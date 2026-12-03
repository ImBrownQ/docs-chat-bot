import os
import tempfile
import unittest

from eval.compare import load_runs, save_runs, select_parsers
from eval.parsers import ALL_PARSERS, ParseOutput


class TestSelectParsers(unittest.TestCase):
    def test_no_names_means_all(self):
        self.assertEqual(select_parsers([]), list(ALL_PARSERS))

    def test_names_pick_parsers(self):
        self.assertEqual([parser.name for parser in select_parsers(["ingestion"])], ["ingestion"])

    def test_unknown_name_is_an_error(self):
        with self.assertRaises(ValueError):
            select_parsers(["nope"])


class TestSavedRuns(unittest.TestCase):
    def test_round_trip_and_missing_file(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "raw.json")
        self.assertEqual(load_runs(path), {})
        runs = {"set": {"ingestion": {"a.pdf": ParseOutput(["x"], 1.0)}}}
        save_runs(runs, path)
        self.assertEqual(load_runs(path), runs)


if __name__ == "__main__":
    unittest.main()
