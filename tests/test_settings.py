import unittest
from pathlib import Path

from ingestion.settings import DB_PATH, PROJECT_ROOT


class TestSettings(unittest.TestCase):
    def test_db_path_does_not_depend_on_the_working_directory(self):
        self.assertTrue(Path(DB_PATH).is_absolute())
        self.assertEqual(Path(DB_PATH).parent, PROJECT_ROOT)

    def test_project_root_holds_the_project(self):
        self.assertTrue((PROJECT_ROOT / "pyproject.toml").is_file())


if __name__ == "__main__":
    unittest.main()
