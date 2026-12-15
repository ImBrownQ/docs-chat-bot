import tempfile
import unittest

from streamlit.testing.v1 import AppTest

from generation.citations import source_label
from generation.prompt import NOT_FOUND
from ingestion.ollama import OllamaError
from ingestion.store import open_table
from retrieval.search import EMPTY_INDEX_MESSAGE, EmptyIndexError
from tests.test_answer import FixedChat
from tests.test_ask import FailingChat
from tests.test_search import DIMENSIONS, QuestionEmbedder, make_chunk, stored_table
from ui.chat_page import NO_CITATION_WARNING, UNEXPECTED_ERROR

QUESTION = "Làm tại nhà mấy ngày?"


def page(table, embedder, chat):
    # AppTest runs this function's source as a script, so imports live inside it
    from ui.chat_page import render_page
    render_page(table, embedder, chat)


def open_page(chat, table=None):
    if table is None:           # an empty LanceDB table is falsy
        table = stored_table()
    return AppTest.from_function(page, args=(table, QuestionEmbedder(), chat)).run()


def ask(app, question=QUESTION):
    return app.chat_input[0].set_value(question).run()


def empty_table():
    folder = tempfile.TemporaryDirectory()
    table = open_table(folder.name, dimensions=DIMENSIONS)
    table.folder = folder       # keep the folder alive as long as the table
    return table


def assistant_messages(app):
    return [message for message in app.chat_message if message.name == "assistant"]


class AnswerThenFail:
    """Answers the first question; Ollama is down for the next one."""
    def __init__(self):
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        if self.calls > 1:
            raise OllamaError("Không kết nối được Ollama.")
        return "Hai ngày [1]."


class AnswerTest(unittest.TestCase):
    def test_answer_is_shown_with_its_sources(self):
        app = ask(open_page(FixedChat("Hai ngày [1].")))

        self.assertEqual(app.exception, [])
        reply = assistant_messages(app)[0]
        self.assertEqual(reply.markdown[0].value, "Hai ngày [1].")
        self.assertEqual(reply.expander[0].label, "Nguồn (1)")
        self.assertIn(f"[1] {source_label(make_chunk(0, ''))}", reply.expander[0].markdown[0].value)

    def test_both_exchanges_stay_with_their_sources(self):
        app = open_page(FixedChat("Hai ngày [1]."))
        ask(app, "câu 1")
        ask(app, "câu 2")

        questions = [message.markdown[0].value for message in app.chat_message if message.name == "user"]
        self.assertEqual(questions, ["câu 1", "câu 2"])
        replies = assistant_messages(app)
        self.assertEqual(len(replies), 2)
        self.assertEqual(replies[0].expander[0].label, "Nguồn (1)")

    def test_blank_question_is_ignored(self):
        chat = FixedChat("Hai ngày [1].")
        app = ask(open_page(chat), "   ")

        self.assertEqual(len(app.chat_message), 0)
        self.assertEqual(chat.sent, [])

    def test_not_found_shows_only_that_sentence(self):
        app = ask(open_page(FixedChat(f"{NOT_FOUND} Ghi chú thêm [1].")))

        reply = assistant_messages(app)[0]
        self.assertEqual([info.value for info in reply.info], [NOT_FOUND])
        self.assertEqual(len(reply.expander), 0)

    def test_answer_without_citation_is_warned(self):
        app = ask(open_page(FixedChat("Hai ngày.")))

        reply = assistant_messages(app)[0]
        self.assertEqual([warning.value for warning in reply.warning], [NO_CITATION_WARNING])
        self.assertEqual(len(reply.expander), 0)

    def test_input_is_locked_while_answering(self):
        app = open_page(FixedChat("Hai ngày [1]."))

        self.assertEqual(app.chat_input[0].proto.submit_mode, app.chat_input[0].proto.SUBMIT_MODE_DISABLE)


class FailureTest(unittest.TestCase):
    def test_ollama_error_shows_message_without_command(self):
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")
        app = ask(open_page(FailingChat(failure)))

        reply = assistant_messages(app)[0]
        self.assertEqual([error.value for error in reply.error], ["Không kết nối được Ollama."])
        self.assertEqual(app.exception, [])

    def test_failure_keeps_earlier_exchanges(self):
        app = ask(open_page(AnswerThenFail()), "câu 1")
        ask(app, "câu 2")

        replies = assistant_messages(app)
        self.assertEqual(replies[0].markdown[0].value, "Hai ngày [1].")
        self.assertEqual(len(replies[1].error), 1)

    def test_unexpected_error_shows_generic_message(self):
        with self.assertLogs("ui.chat_page", level="ERROR"):
            app = ask(open_page(FailingChat(RuntimeError("boom"))))

        reply = assistant_messages(app)[0]
        self.assertEqual([error.value for error in reply.error], [UNEXPECTED_ERROR])

    def test_store_emptied_after_opening_is_not_an_error(self):
        app = ask(open_page(FailingChat(EmptyIndexError())))

        reply = assistant_messages(app)[0]
        self.assertEqual([info.value for info in reply.info], [EMPTY_INDEX_MESSAGE])
        self.assertEqual(len(app.error), 0)


class StoreTest(unittest.TestCase):
    def test_sidebar_counts_files_and_chunks(self):
        app = open_page(FixedChat(""))

        metrics = {metric.label: metric.value for metric in app.sidebar.metric}
        self.assertEqual(metrics, {"Tài liệu": "1", "Đoạn": "6"})

    def test_empty_store_is_an_empty_state(self):
        app = open_page(FixedChat(""), table=empty_table())

        self.assertEqual([info.value for info in app.main.info], [EMPTY_INDEX_MESSAGE])
        self.assertTrue(app.chat_input[0].proto.disabled)
        self.assertEqual(len(app.error), 0)


if __name__ == "__main__":
    unittest.main()
