import unittest

from ui.components.document_names import display_names, readable_titles


class DisplayNamesTest(unittest.TestCase):
    def test_title_is_shown_when_it_names_one_file(self):
        self.assertEqual(display_names({"data/hd_01.pdf": "Hợp đồng thuê"}), {"data/hd_01.pdf": "Hợp đồng thuê"})

    def test_shared_title_falls_back_to_the_file_name(self):
        names = display_names({"data/phieu_nhap.pdf": "CÔNG TY A", "data/phieu_xuat.pdf": "CÔNG TY A"})

        self.assertEqual(names, {"data/phieu_nhap.pdf": "phieu nhap", "data/phieu_xuat.pdf": "phieu xuat"})

    def test_title_that_is_the_file_name_is_made_readable(self):
        self.assertEqual(display_names({"data/hop_dong.pptx": "hop_dong"}), {"data/hop_dong.pptx": "hop dong"})

    def test_same_file_name_in_two_folders_keeps_the_folder(self):
        names = display_names({"data/a/bao_gia.pdf": "bao_gia", "data/b/bao_gia.pdf": "bao_gia"})

        self.assertEqual(names, {"data/a/bao_gia.pdf": "bao gia (a)", "data/b/bao_gia.pdf": "bao gia (b)"})

    def test_readable_titles_leave_out_file_names(self):
        titles = {"data/a.pdf": "Hợp đồng thuê", "data/b_c.pptx": "b_c", "data/d.pdf": "X", "data/e.pdf": "X"}

        self.assertEqual(readable_titles(titles), ["Hợp đồng thuê"])


if __name__ == "__main__":
    unittest.main()
