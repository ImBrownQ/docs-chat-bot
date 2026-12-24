import unicodedata
import unittest

from ingestion.models import Chunk
from ingestion.store import replace_source
from retrieval.document_filter import quoted_source
from retrieval.retriever import ChunkRetriever, document_to_chunk
from tests.store_fakes import QuestionEmbedder, memory_table, vector_at_rank

TITLES = {"data/a.pdf": "Hóa đơn dịch vụ", "data/b.xlsx": "ĐỐI CHIẾU TỒN KHO",
          "data/c.pdf": "Bản lưu", "data/d.pdf": "Bản lưu"}


class QuotedSourceTest(unittest.TestCase):
    def test_quoted_title_picks_its_file(self):
        self.assertEqual(quoted_source("Trong 'Hóa đơn dịch vụ', tổng tiền là bao nhiêu?", TITLES), "data/a.pdf")

    def test_case_is_ignored(self):
        self.assertEqual(quoted_source("Trong 'Đối chiếu tồn kho', mã đầu tiên?", TITLES), "data/b.xlsx")

    def test_no_quoted_title_means_no_filter(self):
        self.assertIsNone(quoted_source("Hóa đơn dịch vụ có tổng tiền bao nhiêu?", TITLES))

    def test_quoted_text_that_is_not_a_title_means_no_filter(self):
        self.assertIsNone(quoted_source("Trong 'Hóa đơn', mã 'Ngày 3' là gì?", TITLES))

    def test_title_shared_by_several_files_means_no_filter(self):
        self.assertIsNone(quoted_source("Trong 'Bản lưu', số phiếu là gì?", TITLES))

    def test_one_title_among_other_quotes_picks_its_file(self):
        question = "Trong 'Ngày 3' của 'ĐỐI CHIẾU TỒN KHO', mã là gì?"

        self.assertEqual(quoted_source(question, TITLES), "data/b.xlsx")

    def test_two_titles_mean_no_filter(self):
        question = "So sánh 'Hóa đơn dịch vụ' và 'Đối chiếu tồn kho'"

        self.assertIsNone(quoted_source(question, TITLES))

    def test_decomposed_unicode_still_matches(self):
        titles = {"data/e.docx": unicodedata.normalize("NFD", "Báo cáo quý")}

        self.assertEqual(quoted_source("Trong 'Báo cáo quý', doanh thu?", titles), "data/e.docx")

    def test_shared_title_and_another_file_mean_no_filter(self):
        self.assertIsNone(quoted_source("So sánh 'Bản lưu' và 'Hóa đơn dịch vụ'", TITLES))

    def test_apostrophe_before_the_quote_is_not_a_quote(self):
        self.assertEqual(quoted_source("What's in 'Hóa đơn dịch vụ'?", TITLES), "data/a.pdf")

    def test_spacing_inside_the_quote_is_ignored(self):
        self.assertEqual(quoted_source("Trong 'Hóa đơn  dịch\u00a0vụ', tổng tiền?", TITLES), "data/a.pdf")

    def test_file_name_shown_in_the_sidebar_counts(self):
        for name in ("c.pdf", "data/b.xlsx", "b"):
            with self.subTest(name=name):
                expected = "data/c.pdf" if name == "c.pdf" else "data/b.xlsx"
                self.assertEqual(quoted_source(f"Trong '{name}', số phiếu là gì?", TITLES), expected)

    def test_curly_and_double_quotes_count(self):
        for question in ("Trong ‘Hóa đơn dịch vụ’, tổng tiền?", "Trong “Hóa đơn dịch vụ”, tổng tiền?",
                         'Trong "Hóa đơn dịch vụ", tổng tiền?'):
            with self.subTest(question=question):
                self.assertEqual(quoted_source(question, TITLES), "data/a.pdf")


def chunk(source, index, title, text):
    return Chunk(chunk_id=f"{source}#{index}", source=source, title=title, heading_path=(), text=text,
                 pages=(1,), element_kinds=("paragraph",))


def two_file_table():
    table = memory_table()
    # a.pdf's chunks are the nearest and share the keywords: without a filter they fill the top results.
    replace_source(table, [chunk("data/a.pdf", index, "Hóa đơn dịch vụ", f"tổng tiền đợt {index}")
                           for index in range(3)], [vector_at_rank(index) for index in range(3)])
    replace_source(table, [chunk("data/b.xlsx", index, "Đối chiếu tồn kho", f"tiền nhập {index}")
                           for index in range(3)], [vector_at_rank(index + 3) for index in range(3)])
    return table


def sources(documents):
    return [document_to_chunk(document).source for document in documents]


class FilteredSearchTest(unittest.TestCase):
    def test_quoted_title_brings_its_file_in_without_shutting_others_out(self):
        # Fused with the unfiltered search: a quote that names the wrong file cannot hide the right one.
        retriever = ChunkRetriever(table=two_file_table(), embedder=QuestionEmbedder(), top_k=2,
                                   filter_by_document=True)

        found = retriever.invoke("Trong 'Đối chiếu tồn kho', tổng tiền là bao nhiêu?")

        self.assertEqual(sorted(sources(found)), ["data/a.pdf", "data/b.xlsx"])

    def test_filter_off_searches_every_file(self):
        retriever = ChunkRetriever(table=two_file_table(), embedder=QuestionEmbedder(), top_k=2)

        found = retriever.invoke("Trong 'Đối chiếu tồn kho', tổng tiền là bao nhiêu?")

        self.assertEqual(sources(found), ["data/a.pdf", "data/a.pdf"])

    def test_question_without_title_searches_every_file(self):
        retriever = ChunkRetriever(table=two_file_table(), embedder=QuestionEmbedder(), top_k=2,
                                   filter_by_document=True)

        self.assertEqual(sources(retriever.invoke("tổng tiền là bao nhiêu?")), ["data/a.pdf", "data/a.pdf"])


if __name__ == "__main__":
    unittest.main()
