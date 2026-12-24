import unittest

from ingestion.document_kind import CONTRACT, KINDS, LEGAL, OTHER, PRICE_LIST, guess_kind


class GuessKindTest(unittest.TestCase):
    def test_contract_from_the_title_or_the_file_name(self):
        self.assertEqual(guess_kind("Hợp đồng thuê căn A-1205", "data/a.pdf"), CONTRACT)
        self.assertEqual(guess_kind("", "data/hop_dong_thue.docx"), CONTRACT)

    def test_legal_documents(self):
        self.assertEqual(guess_kind("Quy định phí quản lý tòa nhà", "data/qd.pdf"), LEGAL)
        self.assertEqual(guess_kind("Chính sách làm việc linh hoạt", "data/x.pdf"), LEGAL)

    def test_price_lists(self):
        self.assertEqual(guess_kind("Bảng giá căn hộ tháng 12", "data/bg.pdf"), PRICE_LIST)

    def test_anything_else_is_other(self):
        self.assertEqual(guess_kind("Biên bản bàn giao", "data/bb.pdf"), OTHER)
        self.assertIn(OTHER, KINDS)


if __name__ == "__main__":
    unittest.main()
