import re
import tempfile
import tomllib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAP_FILE = REPO_ROOT / "docs" / "feature-map.md"
BACKTICK_TOKEN = re.compile(r"`([^`]+)`")
FILE_PATH = re.compile(r"[\w./-]+\.(py|md|json|toml|lock|txt)")
SKIPPED_FILE_NAME = "__init__.py"


def mapped_paths(map_text):
    tokens = BACKTICK_TOKEN.findall(map_text)
    return {token for token in tokens if FILE_PATH.fullmatch(token)}


def top_level_packages(repo_root):
    with open(repo_root / "pyproject.toml", "rb") as pyproject_file:
        pyproject = tomllib.load(pyproject_file)
    packages = pyproject["tool"]["setuptools"]["packages"]
    return [package for package in packages if "." not in package]


def code_files(repo_root):
    candidates = list((repo_root / "tests").glob("*.py"))
    for package in top_level_packages(repo_root):
        candidates.extend((repo_root / package).rglob("*.py"))
    files = set()
    for file_path in candidates:
        if file_path.name == SKIPPED_FILE_NAME:
            continue
        files.add(file_path.relative_to(repo_root).as_posix())
    return files


class TestMappedPaths(unittest.TestCase):
    def test_mapped_paths_extracts_file_paths(self):
        text = "| `ingestion/models.py` | IR |\nXem `docs/handoff/x.md`, `eval/bench_requirements.txt`."
        expected = {"ingestion/models.py", "docs/handoff/x.md", "eval/bench_requirements.txt"}
        self.assertEqual(mapped_paths(text), expected)

    def test_mapped_paths_ignores_non_paths(self):
        text = "`eval.run` `ParsedDocument` `parser.py:12` `python -m eval.run`"
        self.assertEqual(mapped_paths(text), set())


class TestCodeFiles(unittest.TestCase):
    def test_code_files_include_nested_package_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "pyproject.toml").write_text('[tool.setuptools]\npackages = ["pkg"]\n', encoding="utf-8")
            for relative_path in ("pkg/__init__.py", "pkg/a.py", "pkg/sub/b.py", "tests/test_a.py"):
                file_path = temp_root / relative_path
                file_path.parent.mkdir(parents=True, exist_ok=True)
                file_path.write_text("", encoding="utf-8")

            self.assertEqual(code_files(temp_root), {"pkg/a.py", "pkg/sub/b.py", "tests/test_a.py"})


class TestFeatureMap(unittest.TestCase):
    def test_every_mapped_path_exists(self):
        paths = mapped_paths(MAP_FILE.read_text(encoding="utf-8"))
        missing = sorted(path for path in paths if not (REPO_ROOT / path).exists())
        self.assertEqual(missing, [], "feature map names files that do not exist")

    def test_every_code_file_is_mapped(self):
        paths = mapped_paths(MAP_FILE.read_text(encoding="utf-8"))
        unmapped = sorted(code_files(REPO_ROOT) - paths)
        self.assertEqual(unmapped, [], "add these files to docs/feature-map.md")


if __name__ == "__main__":
    unittest.main()
