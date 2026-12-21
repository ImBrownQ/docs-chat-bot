import unittest

import httpx
import ollama

from langchain_core.exceptions import OutputParserException

from generation.graph import MAX_REWRITES, Relevant, Rewritten, search_with_grading
from ingestion.models import Chunk
from ingestion.ollama import OllamaError
from retrieval.retriever import chunk_to_document


def found_chunk(query, word):
    """A document as the real retriever returns it (chunk_to_document); its text names the query."""
    return chunk_to_document(Chunk(chunk_id=f"{query}#{word}", source="data/a.pdf", title="Tài liệu", heading_path=(),
                                   text=f"{query} {word}", pages=(1,), element_kinds=("paragraph",)))


class RecordingRetriever:
    """Returns the documents set for each query (default: two chunks) and keeps the queries it got."""
    def __init__(self, by_query=None):
        self.by_query = by_query or {}
        self.queries = []

    def invoke(self, query, config=None):
        self.queries.append(query)
        default = [found_chunk(query, "một"), found_chunk(query, "hai")]
        return self.by_query.get(query, default)


class ScriptedChat:
    """with_structured_output(schema).invoke(...) gives the next scripted reply for that schema;
    an exception in the script is raised instead."""
    model = "fake-chat"

    def __init__(self, grades=(), rewrites=()):
        self.replies = {Relevant: list(grades), Rewritten: list(rewrites)}
        self.prompts = {Relevant: [], Rewritten: []}

    def with_structured_output(self, schema):
        return StructuredReplies(self, schema)


class StructuredReplies:
    def __init__(self, chat, schema):
        self.chat = chat
        self.schema = schema

    def invoke(self, prompt):
        self.chat.prompts[self.schema].append(prompt)
        reply = self.chat.replies[self.schema].pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def grades(*number_lists):
    return [Relevant(numbers=numbers) for numbers in number_lists]


class SearchWithGradingTest(unittest.TestCase):
    def test_relevant_chunk_answers_from_the_first_search(self):
        retriever = RecordingRetriever()

        state = search_with_grading("Hỏi gì?", retriever, ScriptedChat(grades([2])))

        self.assertTrue(state["relevant"])
        self.assertEqual(retriever.queries, ["Hỏi gì?"])

    def test_grading_never_drops_chunks(self):
        # The 9B grader missed 6.8% of the chunks holding the answer: it only decides whether to search again.
        state = search_with_grading("Hỏi gì?", RecordingRetriever(), ScriptedChat(grades([2])))

        self.assertEqual(len(state["documents"]), 2)

    def test_no_relevant_chunk_rewrites_and_searches_again(self):
        retriever = RecordingRetriever()
        chat = ScriptedChat(grades([]), [Rewritten(question="Hỏi cách khác?")])

        search_with_grading("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?", "Hỏi cách khác?"])

    def test_rewrite_keeps_the_first_search_and_adds_the_second(self):
        # A wrongly rejected first search must not be thrown away: both are merged by rank.
        chat = ScriptedChat(grades([]), [Rewritten(question="Hỏi cách khác?")])

        state = search_with_grading("Hỏi gì?", RecordingRetriever(), chat)

        texts = [document.page_content for document in state["documents"]]
        self.assertEqual(sorted(texts), ["Hỏi cách khác? hai", "Hỏi cách khác? một", "Hỏi gì? hai", "Hỏi gì? một"])
        self.assertEqual(texts[0], "Hỏi gì? một")

    def test_rewrites_stop_at_the_limit_without_grading_again(self):
        retriever = RecordingRetriever()
        chat = ScriptedChat(grades([]), [Rewritten(question="Hỏi cách khác?")])

        search_with_grading("Hỏi gì?", retriever, chat)

        self.assertEqual(len(retriever.queries), 1 + MAX_REWRITES)
        self.assertEqual(len(chat.prompts[Relevant]), 1)

    def test_grader_sees_the_file_and_heading_of_each_chunk(self):
        document = chunk_to_document(Chunk(chunk_id="data/a.pdf#0", source="data/a.pdf", title="Quy chế",
                                           heading_path=("Làm việc từ xa",), text="2 ngày/tuần", pages=(3,),
                                           element_kinds=("paragraph",)))
        chat = ScriptedChat(grades([1]))

        search_with_grading("Hỏi gì?", RecordingRetriever({"Hỏi gì?": [document]}), chat)

        self.assertIn("[1] (a.pdf · trang 3 · Làm việc từ xa)\n2 ngày/tuần", chat.prompts[Relevant][0])

    def test_numbers_outside_the_list_mean_none(self):
        retriever = RecordingRetriever()
        chat = ScriptedChat(grades([9, 0]), [Rewritten(question="Khác?")])

        search_with_grading("Hỏi gì?", retriever, chat)

        self.assertEqual(len(retriever.queries), 2)

    def test_bad_grade_format_keeps_the_plain_flow(self):
        chat = ScriptedChat([OutputParserException("not json")])

        self.assertTrue(search_with_grading("Hỏi gì?", RecordingRetriever(), chat)["relevant"])

    def test_bad_rewrite_format_keeps_the_first_search(self):
        retriever = RecordingRetriever()
        chat = ScriptedChat(grades([]), [OutputParserException("not json")])

        state = search_with_grading("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(len(state["documents"]), 2)

    def test_blank_rewrite_keeps_the_first_search(self):
        retriever = RecordingRetriever()
        chat = ScriptedChat(grades([]), [Rewritten(question="  ")])

        search_with_grading("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])

    def test_ollama_server_error_while_grading_keeps_the_plain_flow(self):
        chat = ScriptedChat([ollama.ResponseError("runner failed", 500)])

        self.assertTrue(search_with_grading("Hỏi gì?", RecordingRetriever(), chat)["relevant"])

    def test_falling_back_is_logged(self):
        chat = ScriptedChat([OutputParserException("not json")])

        with self.assertLogs("generation.graph", level="WARNING") as logged:
            search_with_grading("Hỏi gì?", RecordingRetriever(), chat)

        self.assertIn("Relevant", logged.output[0])

    def test_timeout_while_grading_keeps_the_plain_flow(self):
        chat = ScriptedChat([httpx.ReadTimeout("timed out")])

        self.assertTrue(search_with_grading("Hỏi gì?", RecordingRetriever(), chat)["relevant"])

    def test_ollama_server_error_while_rewriting_keeps_the_first_search(self):
        retriever = RecordingRetriever()
        chat = ScriptedChat(grades([]), [ollama.ResponseError("runner failed", 500)])

        state = search_with_grading("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(len(state["documents"]), 2)

    def test_no_chunks_found_rewrites_without_grading(self):
        retriever = RecordingRetriever({"Hỏi gì?": [], "Khác?": []})
        chat = ScriptedChat(rewrites=[Rewritten(question="Khác?")])

        search_with_grading("Hỏi gì?", retriever, chat)

        self.assertEqual(chat.prompts[Relevant], [])
        self.assertEqual(retriever.queries, ["Hỏi gì?", "Khác?"])

    def test_ollama_down_while_grading_raises_ollama_error(self):
        chat = ScriptedChat([ConnectionError("Failed to connect to Ollama.")])

        with self.assertRaises(OllamaError):
            search_with_grading("Hỏi gì?", RecordingRetriever(), chat)


if __name__ == "__main__":
    unittest.main()
