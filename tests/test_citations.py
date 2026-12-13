import unittest

from generation.citations import cited_chunks, cited_numbers, source_label
from ingestion.models import Chunk


def labelled_chunk(source="data/a.pdf", pages=(3, 4), heading_path=("A", "B"), text="nội dung", index=0):
    return Chunk(
        chunk_id=f"{source}#{index}",
        source=source,
        title="Tiêu đề",
        heading_path=heading_path,
        text=text,
        pages=pages,
        element_kinds=("paragraph",),
    )


class SourceLabelTest(unittest.TestCase):
    def test_pdf_page_range(self):
        self.assertEqual(source_label(labelled_chunk(pages=(3, 4))), "a.pdf · trang 3–4 · A > B")

    def test_single_page(self):
        self.assertEqual(source_label(labelled_chunk(pages=(3,))), "a.pdf · trang 3 · A > B")

    def test_non_contiguous_pages(self):
        self.assertIn("trang 3, 5", source_label(labelled_chunk(pages=(3, 5))))

    def test_docx_without_pages(self):
        self.assertEqual(source_label(labelled_chunk(source="data/q.docx", pages=())), "q.docx · A > B")

    def test_without_heading(self):
        self.assertEqual(source_label(labelled_chunk(pages=(2,), heading_path=())), "a.pdf · trang 2")

    def test_uses_file_name_only(self):
        self.assertTrue(source_label(labelled_chunk(source="data/sub/a.pdf")).startswith("a.pdf"))


class CitedNumbersTest(unittest.TestCase):
    def test_order_of_appearance_without_repeats(self):
        self.assertEqual(cited_numbers("x [2] y [1] z [2]"), [2, 1])

    def test_grouped_numbers(self):
        self.assertEqual(cited_numbers("theo [1, 3]"), [1, 3])

    def test_no_numbers(self):
        self.assertEqual(cited_numbers("không có nguồn"), [])


class CitedChunksTest(unittest.TestCase):
    def test_keeps_the_numbers_the_model_wrote(self):
        chunks = [labelled_chunk(index=index) for index in range(3)]

        self.assertEqual(cited_chunks("a [3] b [1]", chunks), [(3, chunks[2]), (1, chunks[0])])

    def test_out_of_range_numbers_dropped(self):
        chunks = [labelled_chunk(index=index) for index in range(3)]

        self.assertEqual(cited_chunks("[0] [3] [9]", chunks), [(3, chunks[2])])


if __name__ == "__main__":
    unittest.main()
