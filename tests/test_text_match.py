import unittest
import unicodedata

from eval.text_match import contains_all, contains_evidence


class TestContainsEvidence(unittest.TestCase):
    def test_ignores_unicode_form_and_line_breaks(self):
        text = unicodedata.normalize("NFD", "Giám đốc\nĐiều hành")
        self.assertTrue(contains_evidence(text, "Giám đốc Điều hành"))

    def test_thousands_separators_do_not_matter(self):
        self.assertTrue(contains_evidence("Đơn giá 180.000 đồng", "180000"))
        self.assertTrue(contains_evidence("Dư đầu 8,000,000", "8000000"))

    def test_decimals_are_kept(self):
        self.assertFalse(contains_evidence("đạt 38,6 tỷ", "386"))

    def test_number_inside_a_longer_token_does_not_match(self):
        self.assertFalse(contains_evidence("tổng 146 kiện", "46"))
        self.assertFalse(contains_evidence("tỷ lệ 4,6", "6"))
        self.assertTrue(contains_evidence("thực nhập 46.", "46"))

    def test_contains_all(self):
        row = "| VT-A17 | 48 | 46 |"
        self.assertTrue(contains_all(row, ["VT-A17", "48", "46"]))
        self.assertFalse(contains_all(row, ["VT-A17", "99"]))
        self.assertFalse(contains_all(row, []))


if __name__ == "__main__":
    unittest.main()
