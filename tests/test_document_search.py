import unicodedata
import unittest

from generation.answer import answer_question
from generation.document_search import (
    SEARCH_TOOL,
    SEARCH_TOOL_NAME,
    keep_quoted_phrases,
)
from retrieval.document_filter import quoted_phrases, quoted_source
from retrieval.retriever import TOP_K, chunk_to_document
from tests.chat_fakes import RecordingChat, Search, ToolCalls
from tests.store_fakes import make_chunk


def document(index):
    return chunk_to_document(make_chunk(index, f"nội dung {index}"))


def ids(chunks):
    return [chunk.chunk_id for chunk in chunks]


class SearchToolTest(unittest.TestCase):
    def test_tool_is_a_plain_openai_style_declaration(self):
        self.assertIsInstance(SEARCH_TOOL, dict)
        self.assertEqual(SEARCH_TOOL["type"], "function")
        function = SEARCH_TOOL["function"]
        self.assertEqual(function["name"], SEARCH_TOOL_NAME)
        self.assertEqual(function["name"], "search_documents")
        self.assertEqual(function["description"], "Tìm các đoạn liên quan trong tài liệu nội bộ.")
        parameters = function["parameters"]
        self.assertEqual(parameters["type"], "object")
        query = parameters["properties"]["query"]
        self.assertEqual(query["type"], "string")
        self.assertEqual(
            query["description"],
            "Câu hỏi đầy đủ, tự đứng một mình. Giữ nguyên văn câu hỏi của người dùng, kể cả cụm trong ngoặc; "
            "nếu là câu hỏi tiếp theo thì thay đại từ và phần bị lược bằng tên tài liệu hoặc đối tượng lấy từ "
            "ngữ cảnh hội thoại.",
        )
        self.assertEqual(parameters["required"], ["query"])


class KeepQuotedPhrasesTest(unittest.TestCase):
    def test_dropped_quoted_document_name_is_put_back_in_place(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        query = "Điều khoản phạt của hợp đồng thuê A-1205 là gì?"

        kept = keep_quoted_phrases(question, query)

        self.assertEqual(kept, 'Điều khoản phạt của "Hợp đồng thuê A-1205" là gì?')
        self.assertEqual(quoted_source(kept, {"data/a.pdf": "Hợp đồng thuê A-1205"}), "data/a.pdf")
        self.assertEqual(len(quoted_phrases(kept)), 1)

    def test_dropped_quotes_in_place_restore_the_exact_question_for_each_quote_style(self):
        quote_styles = (("'", "'"), ("‘", "’"), ("“", "”"), ('"', '"'))
        for opening, closing in quote_styles:
            with self.subTest(opening=opening):
                question = f"Trong {opening}Hóa đơn dịch vụ{closing}, tổng tiền bao nhiêu?"
                query = "Trong hóa đơn dịch vụ, tổng tiền bao nhiêu?"

                self.assertEqual(keep_quoted_phrases(question, query), question)

    def test_whole_term_check_does_not_replace_inside_a_longer_term(self):
        question = "'Tuần 1' có gì?"
        query = "Tuần 12 có gì?"

        kept = keep_quoted_phrases(question, query)

        self.assertEqual(kept, "Tuần 12 có gì? 'Tuần 1'")

    def test_two_distinct_quoted_titles_are_both_restored_once(self):
        question = ('So sánh "Hợp đồng thuê A-1205" với "Hợp đồng thuê B-1205", '
                    'nhất là "Hợp đồng thuê A-1205".')
        titles = {"data/a.pdf": "Hợp đồng thuê A-1205", "data/b.pdf": "Hợp đồng thuê B-1205"}

        kept = keep_quoted_phrases(question, "So sánh hai hợp đồng")

        self.assertEqual(
            kept,
            'So sánh hai hợp đồng "Hợp đồng thuê A-1205" "Hợp đồng thuê B-1205"',
        )
        self.assertEqual(len(quoted_phrases(kept)), 2)
        self.assertIsNone(quoted_source(kept, titles))

    def test_absent_quoted_phrase_is_appended_with_original_quotes_and_case(self):
        question = "Trong ‘Hóa đơn dịch vụ’, tổng tiền là bao nhiêu?"
        query = "Tổng tiền của hóa đơn là bao nhiêu?"

        kept = keep_quoted_phrases(question, query)

        self.assertEqual(kept, "Tổng tiền của hóa đơn là bao nhiêu? ‘Hóa đơn dịch vụ’")

    def test_decomposed_unicode_question_and_query_are_matched_and_restored_in_nfc(self):
        nfc_question = "'Lịch bảo dưỡng thiết bị tháng 12' có lưu ý gì?"
        query = "Lịch bảo dưỡng thiết bị tháng 12 có lưu ý gì?"
        nfd_question = unicodedata.normalize("NFD", nfc_question)
        nfd_query = unicodedata.normalize("NFD", query)

        kept = keep_quoted_phrases(nfd_question, nfd_query)

        self.assertEqual(kept, nfc_question)

    def test_phrase_with_regex_characters_and_backslash_is_restored_in_place(self):
        title = r"Giá (quý 1) [final] + C:\mới.pdf"
        question = f'"{title}" là gì?'
        query = f"{title} là gì?"

        kept = keep_quoted_phrases(question, query)

        self.assertEqual(kept, question)

    def test_phrase_before_code_continuation_dash_is_appended(self):
        question = 'Điều khoản "Hợp đồng A" là gì?'
        query = "Điều khoản Hợp đồng A-1205 là gì?"

        self.assertEqual(keep_quoted_phrases(question, query), query + ' "Hợp đồng A"')

    def test_phrase_inside_existing_quoted_title_is_appended_without_touching_it(self):
        question = 'Điều khoản "Hợp đồng" là gì?'
        query = "Điều khoản “Hợp đồng thuê A-1205” là gì?"

        self.assertEqual(keep_quoted_phrases(question, query), query + ' "Hợp đồng"')

    def test_candidate_inside_quoted_span_is_skipped_for_a_later_match(self):
        question = 'Điều khoản "Hợp đồng" là gì?'
        query = "Trong “Hợp đồng thuê” có nhắc Hợp đồng không?"

        self.assertEqual(
            keep_quoted_phrases(question, query),
            'Trong “Hợp đồng thuê” có nhắc "Hợp đồng" không?',
        )

    def test_shorter_token_is_not_quoted_inside_a_just_restored_title(self):
        question = '"Hợp đồng thuê A-1205" và "A-1205"'
        query = "Hợp đồng thuê A-1205"

        self.assertEqual(keep_quoted_phrases(question, query), '"Hợp đồng thuê A-1205" "A-1205"')

    def test_hyphen_preceded_by_word_continues_the_term(self):
        question = '"A-1205" là gì?'
        query = "Hợp đồng B-A-1205 là gì?"

        self.assertEqual(keep_quoted_phrases(question, query), query + ' "A-1205"')

    def test_continuation_separators_before_a_word_continue_the_term(self):
        for separator in ("-", "/", "."):
            with self.subTest(separator=separator):
                question = 'Mã "A-1205" là gì?'
                query = f"Mã B{separator}A-1205 là gì?"

                self.assertEqual(keep_quoted_phrases(question, query), query + ' "A-1205"')

    def test_phrase_at_end_before_sentence_punctuation_is_restored_in_place(self):
        for punctuation in (".", "?", ","):
            with self.subTest(punctuation=punctuation):
                question = 'Điều khoản "Hợp đồng A" là gì?'
                query = f"Điều khoản Hợp đồng A{punctuation}"

                self.assertEqual(
                    keep_quoted_phrases(question, query),
                    f'Điều khoản "Hợp đồng A"{punctuation}',
                )

    def test_kept_quoted_phrase_is_not_changed(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        reply = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'

        self.assertEqual(keep_quoted_phrases(question, reply), reply)

    def test_changing_quote_style_still_counts_as_kept(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        reply = "Điều khoản phạt trong “Hợp đồng thuê A-1205” là gì?"

        self.assertEqual(keep_quoted_phrases(question, reply), reply)

    def test_without_quoted_phrases_the_query_is_unchanged(self):
        reply = "Điều khoản phạt trong hợp đồng là gì?"

        self.assertEqual(keep_quoted_phrases("Còn phạt thì sao?", reply), reply)


class AnsweringQueries:
    """Documents per query, remembering which queries were run."""

    def __init__(self, documents_by_query):
        self.documents_by_query = documents_by_query
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return list(self.documents_by_query(query))


def tool_call(query, call_id, name=SEARCH_TOOL_NAME, args=None):
    arguments = {"query": query} if args is None else args
    return {"name": name, "args": arguments, "id": call_id}


class SearchQueriesTest(unittest.TestCase):
    def test_duplicate_query_calls_run_the_query_once(self):
        retriever = AnsweringQueries(lambda query: [document(0), document(1)])
        chat = RecordingChat([
            ToolCalls([tool_call("trùng", "c1"), tool_call("trùng", "c2")]),
            "Đáp [1].",
        ])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["trùng"])
        self.assertEqual(ids(answer.chunks), ["data/a.pdf#0", "data/a.pdf#1"])

    def test_many_calls_drop_duplicates_keep_order_and_cap_at_top_k(self):
        overlapping = [document(0), document(1)]
        second = [document(0), document(2), document(3), document(4), document(5), document(6)]
        retriever = AnsweringQueries(lambda query: overlapping if query == "một" else second)
        chat = RecordingChat([
            ToolCalls([tool_call("một", "c1"), tool_call("hai", "c2")]),
            "Đáp [1].",
        ])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["một", "hai"])
        chunk_ids = [chunk.chunk_id for chunk in answer.chunks]
        self.assertEqual(len(chunk_ids), TOP_K)
        self.assertEqual(len(chunk_ids), len(set(chunk_ids)))
        self.assertEqual(chunk_ids[:2], ["data/a.pdf#0", "data/a.pdf#1"])
        self.assertEqual(chunk_ids[2:], ["data/a.pdf#2", "data/a.pdf#3", "data/a.pdf#4"])

    def test_several_queries_interleave_via_rrf(self):
        first = [document(0), document(1), document(2)]
        second = [document(3), document(4), document(5)]
        retriever = AnsweringQueries(lambda query: first if query == "a" else second)
        chat = RecordingChat([
            ToolCalls([tool_call("a", "c1"), tool_call("b", "c2")]),
            "Đáp [1].",
        ])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(
            [chunk.chunk_id for chunk in answer.chunks],
            ["data/a.pdf#0", "data/a.pdf#3", "data/a.pdf#1", "data/a.pdf#4", "data/a.pdf#2"],
        )
        self.assertEqual(answer.rewritten_question, "a | b")

    def test_one_query_keeps_the_retriever_order_untouched(self):
        retriever = AnsweringQueries(lambda query: [document(3), document(0), document(1), document(0)])
        chat = RecordingChat([Search("một câu"), "Đáp [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["một câu"])
        self.assertEqual(
            [chunk.chunk_id for chunk in answer.chunks],
            ["data/a.pdf#3", "data/a.pdf#0", "data/a.pdf#1"],
        )

    def test_one_query_caps_more_than_top_k_documents(self):
        documents = [document(index) for index in range(TOP_K + 2)]
        retriever = AnsweringQueries(lambda query: documents)
        chat = RecordingChat([Search("một câu"), "Đáp [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(
            [chunk.chunk_id for chunk in answer.chunks],
            [f"data/a.pdf#{index}" for index in range(TOP_K)],
        )

    def test_one_query_skips_duplicate_in_the_middle_without_stopping(self):
        retriever = AnsweringQueries(
            lambda query: [document(0), document(1), document(0), document(2)])
        chat = RecordingChat([Search("một câu"), "Đáp [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(
            [chunk.chunk_id for chunk in answer.chunks],
            ["data/a.pdf#0", "data/a.pdf#1", "data/a.pdf#2"],
        )

    def test_query_surrounding_spaces_are_trimmed_for_search_and_rewritten_question(self):
        retriever = AnsweringQueries(lambda query: [document(0)])
        chat = RecordingChat([Search("  Câu độc lập?  "), "Đáp [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Câu độc lập?"])
        self.assertEqual(answer.rewritten_question, "Câu độc lập?")

    def test_unknown_tool_and_bad_query_search_with_the_original_question(self):
        retriever = AnsweringQueries(lambda query: [document(0)])
        bad_calls = [
            tool_call("câu khác", "c1", name="đọc_file"),
            tool_call(None, "c2", args={}),
            tool_call(None, "c3", args={"query": 123}),
            tool_call(None, "c4", args={"query": "   "}),
        ]
        chat = RecordingChat([ToolCalls(bad_calls), "Đáp [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(answer.rewritten_question, "")

    def test_quoted_title_is_restored_on_the_search_query(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        retriever = AnsweringQueries(lambda query: [document(0)])
        chat = RecordingChat([
            Search("Điều khoản phạt của hợp đồng thuê A-1205 là gì?"),
            "Đáp [1].",
        ])

        answer = answer_question(question, retriever, chat)

        self.assertEqual(len(retriever.queries), 1)
        query = retriever.queries[0]
        self.assertEqual(query, 'Điều khoản phạt của "Hợp đồng thuê A-1205" là gì?')
        self.assertEqual(answer.rewritten_question, query)
        self.assertEqual(quoted_source(query, {"data/a.pdf": "Hợp đồng thuê A-1205"}), "data/a.pdf")

    def test_two_quoted_titles_are_both_restored_on_the_search_query(self):
        question = 'So sánh "Hợp đồng thuê A-1205" với "Hợp đồng thuê B-1205".'
        titles = {"data/a.pdf": "Hợp đồng thuê A-1205", "data/b.pdf": "Hợp đồng thuê B-1205"}
        retriever = AnsweringQueries(lambda query: [document(0)])
        chat = RecordingChat([Search("So sánh hai hợp đồng"), "Đáp [1]."])

        answer = answer_question(question, retriever, chat)

        self.assertEqual(len(retriever.queries), 1)
        query = retriever.queries[0]
        self.assertEqual(query, 'So sánh hai hợp đồng "Hợp đồng thuê A-1205" "Hợp đồng thuê B-1205"')
        self.assertEqual(len(quoted_phrases(query)), 2)
        self.assertIsNone(quoted_source(query, titles))
        self.assertEqual(answer.rewritten_question, query)

    def test_restoring_quotes_in_place_to_the_exact_question_gives_empty_rewritten_question(self):
        question = "'Lịch bảo dưỡng thiết bị tháng 12' có lưu ý gì?"
        query = "Lịch bảo dưỡng thiết bị tháng 12 có lưu ý gì?"
        retriever = AnsweringQueries(lambda query: [document(0)])
        chat = RecordingChat([Search(query), "Đáp [1]."])

        answer = answer_question(question, retriever, chat)

        self.assertEqual(retriever.queries, [question])
        self.assertEqual(answer.rewritten_question, "")

    def test_same_query_as_question_leaves_rewritten_question_empty(self):
        retriever = AnsweringQueries(lambda query: [document(0)])
        chat = RecordingChat([Search("Hỏi gì?"), "Đáp [1]."])

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(answer.rewritten_question, "")


if __name__ == "__main__":
    unittest.main()
