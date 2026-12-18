import unittest
from pathlib import Path

from ingestion.settings import PROJECT_ROOT, SPARSE_CACHE


class TestSettings(unittest.TestCase):
    def test_bm25_model_cache_does_not_depend_on_the_working_directory(self):
        self.assertTrue(Path(SPARSE_CACHE).is_absolute())
        self.assertTrue(Path(SPARSE_CACHE).is_relative_to(PROJECT_ROOT))

    def test_project_root_holds_the_project(self):
        self.assertTrue((PROJECT_ROOT / "pyproject.toml").is_file())


if __name__ == "__main__":
    unittest.main()
