import dataclasses
import unittest

from tests.test_file_status import make_status
from ui.file_warnings import describe


class TestDescribe(unittest.TestCase):
    def test_failure_with_old_rows_says_the_old_version_is_used(self):
        status = make_status(status="parse_error", reason="data/a.pdf: file hỏng")

        self.assertEqual(describe(status), "**data/a.pdf**: Không đọc được file. data/a.pdf: file hỏng "
                                           "(đang dùng bản cũ)")

    def test_failure_of_a_new_file_says_it_is_not_in_the_store(self):
        status = dataclasses.replace(make_status(status="no_text", reason="không có chữ"), in_store=False)

        self.assertTrue(describe(status).endswith("(chưa có trong kho)"))

    def test_warning_lists_the_parser_warnings(self):
        status = make_status(status="warning")

        self.assertEqual(describe(status), "**data/a.pdf**: Có cảnh báo. trang 2 mờ (đã nạp)")


if __name__ == "__main__":
    unittest.main()
