import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_FOLDERS = ("ingestion", "eval", "tests")
BANNED_MODULES = {"pymupdf", "fitz", "pymupdf4llm"}          # AGPL
BANNED_PACKAGES = ("pymupdf", "pymupdf4llm", "pymupdf_layout")
LOCK_LINE = re.compile(r"^[A-Za-z0-9_.\-]+==[^\s;]+( ; .+)?$")     # name==version, maybe a platform marker
PINNED = re.compile(r'"([A-Za-z0-9_.\-]+==[^"]+)"')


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


def lock_lines():
    lines = (ROOT / "requirements.lock").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line.strip()]


class TestLockFile(unittest.TestCase):
    def test_every_line_is_a_pinned_package(self):
        bad_lines = [line for line in lock_lines() if not LOCK_LINE.match(line)]
        self.assertEqual(bad_lines, [])

    def test_every_declared_package_is_locked_at_its_version(self):
        content = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        declared = PINNED.findall(content.split("[project.optional-dependencies]")[0])
        locked = {line.split(" ;")[0].lower().replace("_", "-") for line in lock_lines()}
        missing = [pin for pin in declared if pin.lower().replace("_", "-") not in locked]
        self.assertEqual(missing, [])


class TestPythonVersion(unittest.TestCase):
    def test_python_version_matches_lock(self):
        # the lock was resolved and checked for Python 3.13 only
        content = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('requires-python = ">=3.13,<3.14"', content)


if __name__ == "__main__":
    unittest.main()
