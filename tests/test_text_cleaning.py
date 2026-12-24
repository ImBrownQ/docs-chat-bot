import unicodedata
import unittest

from ingestion.text_cleaning import clean_text, is_garbled


class TestCleanText(unittest.TestCase):
    def test_nfc_and_invisible_chars(self):
        nfd = unicodedata.normalize("NFD", "Việt Nam")
        self.assertNotEqual(nfd, "Việt Nam")
        self.assertEqual(clean_text(nfd), "Việt Nam")
        self.assertEqual(clean_text("a\u200bb­c﻿\x07d"), "abcd")
        self.assertEqual(clean_text("a\xa0\xa0 b\t c"), "a b c")
        self.assertEqual(clean_text("ﬁnance"), "finance")  # ligature fi


class TestIsGarbled(unittest.TestCase):
    def test_garbled_detection(self):
        self.assertTrue(is_garbled("�" * 30 + "abc"))
        self.assertTrue(is_garbled("" * 30 + "abc"))
        self.assertFalse(is_garbled("Doanh thu quý đạt 38,6 tỷ đồng"))


if __name__ == "__main__":
    unittest.main()
