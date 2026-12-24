import tempfile
import unittest
from pathlib import Path

from ingestion.source_files import read_source


class ReadSourceTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        (self.root / "data").mkdir()
        (self.root / "data" / "a.pdf").write_bytes(b"%PDF-1.4")
        (self.root.parent / f"outside-{self.root.name}.txt").write_bytes(b"secret")
        self.outside = self.root.parent / f"outside-{self.root.name}.txt"
        self.addCleanup(self.outside.unlink)

    def test_relative_source_inside_the_project_is_read(self):
        self.assertEqual(read_source("data/a.pdf", root=self.root), b"%PDF-1.4")

    def test_missing_source_returns_none(self):
        self.assertIsNone(read_source("data/missing.pdf", root=self.root))

    def test_relative_path_escaping_the_project_is_refused(self):
        self.assertIsNone(read_source(f"../{self.outside.name}", root=self.root))

    def test_absolute_source_is_read(self):
        self.assertEqual(read_source(str(self.outside), root=self.root), b"secret")


if __name__ == "__main__":
    unittest.main()
