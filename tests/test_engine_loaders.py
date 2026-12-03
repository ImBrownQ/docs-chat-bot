import unittest

from types import SimpleNamespace

from eval.engine_loaders import element_markdown, marker_environment, mineru_tier


class TestEngineSettings(unittest.TestCase):
    def test_mineru_office_files_only_support_the_flash_tier(self):
        self.assertEqual(mineru_tier("a.pdf", "standard"), "standard")
        self.assertEqual(mineru_tier("a.docx", "standard"), "flash")
        self.assertEqual(mineru_tier("a.XLSX", "basic"), "flash")

    def test_unstructured_table_uses_its_html(self):
        table = SimpleNamespace(text="a 1", metadata=SimpleNamespace(text_as_html="<table>a</table>"))
        plain = SimpleNamespace(text="b", metadata=SimpleNamespace(text_as_html=None))
        self.assertEqual([element_markdown(table), element_markdown(plain)], ["<table>a</table>", "b"])

    def test_marker_finds_homebrew_libraries_without_dropping_the_environment(self):
        environment = marker_environment({"HOME": "/h"})
        self.assertEqual(environment["HOME"], "/h")
        self.assertIn("/opt/homebrew/lib", environment["DYLD_FALLBACK_LIBRARY_PATH"])


if __name__ == "__main__":
    unittest.main()
