import dataclasses
import unittest

from tests.test_file_status import make_status
from ui.components.file_warnings import describe

NAMES = {"data/a.pdf": "Hợp đồng thuê"}


class TestDescribe(unittest.TestCase):
    def test_failure_with_old_rows_says_the_old_version_is_used(self):
        status = make_status(status="parse_error", reason="data/a.pdf: docling failed")

        self.assertEqual(describe(status, NAMES),
                         "**Hợp đồng thuê**: không mở được. File có thể bị hỏng hoặc có mật khẩu, hãy lưu lại rồi "
                         "thêm lại. Trợ lý đang dùng bản cũ.")

    def test_failure_of_a_new_file_does_not_mention_an_old_version(self):
        status = dataclasses.replace(make_status(status="no_text", reason="không có chữ"), in_store=False)

        self.assertEqual(describe(status, {}), "**a**: không đọc được chữ. Hãy quét lại rõ hơn rồi thêm lại.")

    def test_parser_warning_is_not_shown(self):
        line = describe(make_status(status="warning"), NAMES)

        self.assertNotIn("trang 2 mờ", line)
        self.assertIn("đối chiếu với file gốc", line)


if __name__ == "__main__":
    unittest.main()
