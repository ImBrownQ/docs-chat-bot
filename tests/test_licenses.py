import importlib.metadata
import sys
import unittest
from pathlib import Path

LOCK_FILE = Path(__file__).resolve().parent.parent / "requirements.lock"
WEAK_COPYLEFT_NAMES = ("LGPL", "GNU LESSER GENERAL PUBLIC LICENSE", "GNU LIBRARY OR LESSER GENERAL PUBLIC LICENSE")
STRONG_COPYLEFT_NAMES = ("GPL", "AFFERO", "GENERAL PUBLIC LICENSE")
WINDOWS_ONLY_MARKER = 'sys_platform == "win32"'
MAX_LICENSE_NAME_CHARS = 200            # longer values are full texts quoting bundled licenses


def is_strong_copyleft(license_name):
    remaining = license_name.upper()
    for name in WEAK_COPYLEFT_NAMES:
        remaining = remaining.replace(name, "")
    return any(name in remaining for name in STRONG_COPYLEFT_NAMES)


def declared_licenses(distribution_name):
    metadata = importlib.metadata.metadata(distribution_name)
    declared = list(metadata.get_all("License-Expression") or [])
    for classifier in metadata.get_all("Classifier") or []:
        if classifier.startswith("License ::"):
            declared.append(classifier)
    for value in metadata.get_all("License") or []:
        if len(value) <= MAX_LICENSE_NAME_CHARS:
            declared.append(value)
    return declared


def locked_names():
    names = []
    for line in LOCK_FILE.read_text(encoding="utf-8").splitlines():
        if WINDOWS_ONLY_MARKER in line and sys.platform != "win32":
            continue                    # not installed here
        if "==" in line.split(";")[0]:
            names.append(line.split("==")[0].strip())
    return names


class TestLicenses(unittest.TestCase):
    def test_classifier(self):
        self.assertTrue(is_strong_copyleft("GNU AFFERO GPL 3.0"))
        self.assertTrue(is_strong_copyleft("License :: OSI Approved :: GNU General Public License v3"))
        self.assertFalse(is_strong_copyleft("LGPL-3.0-or-later"))
        self.assertFalse(is_strong_copyleft("Apache-2.0"))

    def test_no_strong_copyleft(self):
        offenders = {}
        for name in locked_names():
            found = [value for value in declared_licenses(name) if is_strong_copyleft(value)]
            if found:
                offenders[name] = found
        self.assertEqual(offenders, {})


if __name__ == "__main__":
    unittest.main()
