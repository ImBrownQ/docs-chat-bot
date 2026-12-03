import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_FOLDERS = ("ingestion", "eval", "tests")
BANNED_MODULES = {"pymupdf", "fitz", "pymupdf4llm"}          # AGPL
BANNED_PACKAGES = ("pymupdf", "pymupdf4llm", "pymupdf_layout")


def imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".")[0])
    return modules


class TestNoPyMuPDF(unittest.TestCase):
    def test_no_source_file_imports_it(self):
        offenders = []
        for folder in SOURCE_FOLDERS:
            for path in (ROOT / folder).rglob("*.py"):
                if imported_modules(path) & BANNED_MODULES:
                    offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [])

    def test_not_declared_or_locked(self):
        for name in ("pyproject.toml", "requirements.lock"):
            content = (ROOT / name).read_text(encoding="utf-8").lower()
            for package in BANNED_PACKAGES:
                self.assertNotIn(package, content, name)



class TestPythonVersion(unittest.TestCase):
    def test_python_version_matches_lock(self):
        # the lock was resolved and checked for Python 3.13 only
        content = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('requires-python = ">=3.13,<3.14"', content)


if __name__ == "__main__":
    unittest.main()
