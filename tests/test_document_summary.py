import dataclasses
import unittest

from langchain_core.messages import AIMessage

from generation.prompt import NOT_FOUND
from generation.summary import summarize_document, summary_batches
from ingestion.ollama import OllamaError
from ingestion.store import replace_source
from tests.store_fakes import make_chunk, memory_files_table, memory_table, vector_at_rank
from tests.test_ask import temporary_log_path
from tests.test_qa_log import read_lines
from ui.services.api_client import ApiClient

CHUNKS = tuple(dataclasses.replace(make_chunk(index, f"Nội dung đoạn {index + 1}."), chunk_id=f"data/a.pdf#{index}")
               for index in range(4))


class RecordingChat:
    model = "fake-chat"

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        if not self.replies:
            raise AssertionError("unexpected extra model call")
        return AIMessage(content=self.replies.pop(0))


def user_text(messages):
    return messages[1]["content"]


class SummaryBatchesTest(unittest.TestCase):
    def test_batches_keep_every_chunk_and_stay_under_the_limit(self):
        batches = summary_batches(CHUNKS, max_chars=40)

        self.assertEqual([chunk for batch in batches for chunk in batch], list(CHUNKS))
        self.assertGreater(len(batches), 1)
        for batch in batches:
            text = "".join(chunk.text for chunk in batch)
            self.assertLessEqual(len(text), 40)

    def test_a_single_long_chunk_is_its_own_batch(self):
        long_chunk = dataclasses.replace(make_chunk(0, "x" * 500), chunk_id="data/a.pdf#0")

        self.assertEqual(summary_batches([long_chunk], max_chars=40), [[long_chunk]])


class SummarizeDocumentTest(unittest.TestCase):
    def test_one_batch_asks_for_the_summary_with_citations(self):
        chat = RecordingChat(["Nhân viên được làm tại nhà [2]."])

        answer = summarize_document(CHUNKS[:2], chat)

        self.assertEqual(len(chat.sent), 1)
        self.assertIn("Nội dung đoạn 1.", user_text(chat.sent[0]))
        self.assertIn("Nội dung đoạn 2.", user_text(chat.sent[0]))
        self.assertEqual(answer.text, "Nhân viên được làm tại nhà [2].")
        self.assertEqual(answer.citations, ((2, CHUNKS[1]),))
        self.assertTrue(answer.cited)
        self.assertEqual(answer.chunks, CHUNKS[:2])

    def test_long_document_is_summarized_in_batches_then_reduced(self):
        chat = RecordingChat(["- Ý một [1]", "- Ý hai [4]", "Tóm tắt: Ý một [1] và Ý hai [4]."])

        answer = summarize_document(CHUNKS, chat, max_chars=40)

        self.assertEqual(len(chat.sent), 3)
        self.assertIn("[4]", user_text(chat.sent[1]))
        self.assertIn("Ý một [1]", user_text(chat.sent[2]))
        self.assertIn("Ý hai [4]", user_text(chat.sent[2]))
        self.assertEqual(answer.text, "Tóm tắt: Ý một [1] và Ý hai [4].")
        self.assertEqual([chunk for number, chunk in answer.citations], [CHUNKS[0], CHUNKS[3]])

    def test_every_found_chunk_is_kept_for_the_source_cards(self):
        answer = summarize_document(CHUNKS[:2], RecordingChat(["Ý [1]."]))

        self.assertEqual(answer.chunks, CHUNKS[:2])

    def test_not_found_reply_is_normalized(self):
        answer = summarize_document(CHUNKS[:2], RecordingChat([f"{NOT_FOUND} Ghi chú [1]."]))

        self.assertTrue(answer.not_found)
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.citations, ())

    def test_ollama_error_is_turned_into_an_ollama_error(self):
        class DownChat:
            model = "fake-chat"

            def invoke(self, messages):
                raise ConnectionError("refused")

        with self.assertRaises(OllamaError) as caught:
            summarize_document(CHUNKS[:2], DownChat())

        self.assertEqual(caught.exception.hint, "ollama serve")


class DownChat:
    model = "fake-chat"

    def invoke(self, messages):
        raise ConnectionError("refused")


class ApiSummarizeTest(unittest.TestCase):
    def api_with(self, chat, log_path):
        table = memory_table()
        replace_source(table, [CHUNKS[0]], [vector_at_rank(0)])
        return ApiClient(table=table, files_table=memory_files_table(), chat=chat, log_path=log_path)

    def test_summary_is_an_exchange_and_is_logged(self):
        log_path = temporary_log_path()
        api = self.api_with(RecordingChat(["Nội dung chính [1]."]), log_path)

        exchange = api.summarize("data/a.pdf")

        self.assertEqual(exchange.question, "Tóm tắt tài liệu “Tiêu đề”")
        self.assertFalse(exchange.answer.not_found)
        self.assertEqual(exchange.answer.text, "Nội dung chính [1].")
        [record] = read_lines(log_path)
        self.assertEqual((record["type"], record["channel"], record["question"]), ("answer", "ui", exchange.question))
        self.assertEqual(record["id"], exchange.record_id)

    def test_ollama_failure_is_an_exchange_with_the_service_error(self):
        log_path = temporary_log_path()
        api = self.api_with(DownChat(), log_path)

        exchange = api.summarize("data/a.pdf")

        self.assertIsNone(exchange.answer)
        self.assertTrue(exchange.error)
        [record] = read_lines(log_path)
        self.assertTrue(record["error"])


if __name__ == "__main__":
    unittest.main()


class BoundedReduceTest(unittest.TestCase):
    class ShrinkChat:
        model = "fake-chat"

        def __init__(self):
            self.sent = []

        def invoke(self, messages):
            self.sent.append(messages)
            content = messages[1]["content"]
            if content.startswith("Các đoạn tài liệu:"):
                return AIMessage(content="- Ý dài từ đoạn [1] " + "nội dung " * 8)
            return AIMessage(content="- Gộp ngắn [1]")

    def test_reduce_prompts_stay_under_the_budget_for_long_notes(self):
        chunks = tuple(dataclasses.replace(make_chunk(index, f"Đoạn {index}."), chunk_id=f"data/a.pdf#{index}")
                       for index in range(4))
        chat = self.ShrinkChat()

        answer = summarize_document(chunks, chat, max_chars=10, reduce_chars=60)

        map_calls = [messages for messages in chat.sent if user_text(messages).startswith("Các đoạn tài liệu:")]
        reduce_calls = [messages for messages in chat.sent if user_text(messages).startswith("Các ý đã trích:")]
        self.assertEqual(len(map_calls), 4)
        self.assertGreater(len(reduce_calls), 2)
        for messages in reduce_calls:
            notes_part = user_text(messages).split("\n\n", 1)[1]
            self.assertLessEqual(len(notes_part), 60 + 120)
        self.assertEqual(answer.text, "- Gộp ngắn [1]")
        self.assertEqual(answer.citations[0][1], chunks[0])


class AlwaysLongChat:
    model = "fake-chat"

    def __init__(self):
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        return AIMessage(content="x" * 200)


class ReduceTerminationTest(unittest.TestCase):
    def test_note_batches_resets_size_after_a_flush(self):
        from generation.summary import note_batches
        notes = ["a" * 30, "b" * 30, "c" * 30, "d" * 30, "e" * 30]

        batches = note_batches(notes, max_chars=65)

        self.assertEqual([len(batch) for batch in batches], [2, 2, 1])

    def test_reduce_always_terminates_on_a_model_that_never_shortens_notes(self):
        chunks = tuple(dataclasses.replace(make_chunk(index, f"Đoạn {index}."), chunk_id=f"data/a.pdf#{index}")
                       for index in range(2))
        chat = AlwaysLongChat()

        answer = summarize_document(chunks, chat, max_chars=10, reduce_chars=60)

        self.assertEqual(answer.text, "x" * 200)
        reduce_prompts = [user_text(m) for m in chat.sent if user_text(m).startswith("Các ý đã trích:")]
        self.assertLess(len(reduce_prompts), 40)
        for prompt in reduce_prompts:
            notes_part = prompt.split("\n\n", 1)[1].rsplit("\n\n" + "Viết bản tóm tắt", 1)[0]
            self.assertLessEqual(len(notes_part), 60)
