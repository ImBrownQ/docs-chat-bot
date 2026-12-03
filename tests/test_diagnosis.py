import unittest

from eval.diagnosis import diagnose
from eval.question import Question


def question(evidence):
    return Question("q", "?", "!", "a.pdf", evidence, "table_row", "text")


class TestDiagnose(unittest.TestCase):
    def test_hit(self):
        self.assertEqual(diagnose(question(["A-1", "9"]), ["A-1 | 9"]), "hit")

    def test_split_across_units(self):
        self.assertEqual(diagnose(question(["A-1", "chín"]), ["A-1", "chín"]), "split")

    def test_present_but_written_differently(self):
        self.assertEqual(diagnose(question(["Giá trị", "8000000"]), ["GIA TRI 8000000.0"]), "altered")

    def test_dash_variant_is_written_differently(self):
        self.assertEqual(diagnose(question(["ngày 18–19/11"]), ["ngày 18-19/11"]), "altered")

    def test_absent(self):
        self.assertEqual(diagnose(question(["PL-104"]), ["khác"]), "absent")


if __name__ == "__main__":
    unittest.main()
