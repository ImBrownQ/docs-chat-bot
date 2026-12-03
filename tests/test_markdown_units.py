import unittest

from eval.markdown_units import split_markdown_blocks, strip_markdown, unit_stats


class TestMarkdownUnits(unittest.TestCase):
    def test_blocks_split_on_blank_lines(self):
        self.assertEqual(split_markdown_blocks("# A\n\nb\nc\n\n\n|x|y|\n|1|2|\n"),
                         ["# A", "b\nc", "|x|y|\n|1|2|"])

    def test_code_fence_is_one_block_even_with_blank_lines(self):
        markdown = "intro\n```\nrow 1\n\nrow 2\n```\nafter"
        self.assertEqual(split_markdown_blocks(markdown), ["intro", "```\nrow 1\n\nrow 2\n```", "after"])

    def test_strip_markdown_keeps_content(self):
        self.assertEqual(strip_markdown("## **Tiêu đề** `mã` _nghiêng_"), "Tiêu đề mã nghiêng")
        self.assertEqual(strip_markdown("|9 giờ 30<br>đến 16 giờ|"), "|9 giờ 30 đến 16 giờ|")
        self.assertEqual(strip_markdown("```\nKhối B1  1\n```").strip(), "Khối B1  1")
        self.assertEqual(strip_markdown("ma_so_01"), "ma_so_01")

    def test_strip_markdown_removes_comments_escapes_and_entities(self):
        self.assertEqual(strip_markdown("<!-- image -->A &amp; B").strip(), "A & B")
        self.assertEqual(strip_markdown(r"CL\-02 ma\_so"), "CL-02 ma_so")


    def test_strip_markdown_removes_html_tags_but_not_comparisons(self):
        html_table = '<div style="x"><table border="1"><tr><td>Mã</td><td>9</td></tr></table></div>'
        self.assertEqual(strip_markdown(html_table).split(), ["Mã", "9"])
        self.assertNotIn("1", strip_markdown(html_table))
        self.assertEqual(strip_markdown("a < b > c"), "a < b > c")


    def test_strip_markdown_drops_inlined_images(self):
        self.assertEqual(strip_markdown("a ![](data:image/jpeg;base64,/9j/4AAQ+x=) b").split(), ["a", "b"])


class TestUnitStats(unittest.TestCase):
    def test_count_median_and_max(self):
        self.assertEqual(unit_stats({"a": ["x", "xxx"], "b": ["xxxxx"]}), (3, 3, 5))
        self.assertEqual(unit_stats({}), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
