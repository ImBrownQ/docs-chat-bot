import base64
import dataclasses
import unittest

from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from generation.prompt import NOT_FOUND
from ingestion.file_status import save_status
from ingestion.ollama import OllamaError
from ingestion.store import replace_source
from retrieval.retriever import EMPTY_INDEX_MESSAGE, EmptyIndexError
from tests.chat_fakes import route_reply
from tests.store_fakes import (
    make_chunk,
    memory_files_table,
    memory_table,
    stored_table,
    unreachable_store,
    vector_at_rank,
)
from tests.test_answer import FixedChat
from tests.test_ask import FailingChat, temporary_log_path
from tests.test_file_status import make_status
from tests.test_generation_rewrite import RecordingChat as ScriptedChat
from tests.test_qa_log import read_lines
from tests.test_retriever import retriever_for
from ui.components.answer import NO_CITATION_WARNING
from ui.components.conversations import NEW_CHAT_KEY
from ui.components.sources import FULL_TEXT_BUTTON
from ui.config import SERVICE_ERROR
from ui.services.api_client import ApiClient
from ui.state.session import PENDING_KEY, WAITING_KEY

QUESTION = "Làm tại nhà mấy ngày?"


def page(api):
    # AppTest runs this function's source as a script, so imports live inside it
    from ui.views.chat import render_chat

    def open_library():
        pass

    render_chat(api, open_library)


def open_page(chat, table=None, log_path=None, files_table=None, retriever=None):
    if table is None:
        table = stored_table()
    if log_path is None:
        log_path = temporary_log_path()
    if files_table is None:
        files_table = memory_files_table()
    api = ApiClient(table=table, files_table=files_table, retriever=retriever or retriever_for(table), chat=chat,
                    log_path=log_path)
    return AppTest.from_function(page, args=(api,)).run()


def ask(app, question=QUESTION):
    if len(app.chat_input) == 0:
        from ui.components.start_screen import HERO_BUTTON
        app.text_input(key="hero-question-input").set_value(question)
        [submit] = [button for button in app.button if button.label == HERO_BUTTON]
        submit.click()
        submit.run()
        return app
    return app.chat_input[0].set_value(question).run()


def empty_table():
    return memory_table()


def assistant_messages(app):
    return [message for message in app.chat_message if message.name == "assistant"]


class AnswerThenFail:
    """Answers the first question; Ollama is down for the next one."""
    model = "fake-chat"

    def __init__(self):
        self.calls = 0

    def invoke(self, messages):
        routed = route_reply(messages)
        if routed is not None:
            return routed
        self.calls += 1
        if self.calls > 1:
            raise OllamaError("Không kết nối được Ollama.")
        return AIMessage(content="Hai ngày [1].")


class AnswerTest(unittest.TestCase):
    def test_answer_is_shown_with_its_sources(self):
        app = ask(open_page(FixedChat("Hai ngày [1].")))

        self.assertEqual(app.exception, [])
        reply = assistant_messages(app)[0]
        values = [markdown.value for markdown in reply.markdown]
        self.assertEqual(values[0], "Hai ngày [1].")
        self.assertIn("**Nguồn (1)**", values)
        self.assertIn("**[1] Tiêu đề · trang 1 · Chương 1**", values)

    def test_both_exchanges_stay_with_their_sources(self):
        app = open_page(FixedChat("Hai ngày [1]."))
        ask(app, "câu 1")
        ask(app, "câu 2")

        questions = [message.markdown[0].value for message in app.chat_message if message.name == "user"]
        self.assertEqual(questions, ["câu 1", "câu 2"])
        replies = assistant_messages(app)
        self.assertEqual(len(replies), 2)
        self.assertIn("**Nguồn (1)**", [markdown.value for markdown in replies[0].markdown])

    def test_blank_question_is_ignored(self):
        chat = FixedChat("Hai ngày [1].")
        app = ask(open_page(chat), "   ")

        self.assertEqual(len(app.chat_message), 0)
        self.assertEqual(chat.sent, [])

    def test_not_found_shows_only_that_sentence(self):
        app = ask(open_page(FixedChat(f"{NOT_FOUND} Ghi chú thêm [1].")))

        reply = assistant_messages(app)[0]
        self.assertEqual([info.value for info in reply.info], [NOT_FOUND])
        self.assertNotIn("**Nguồn (1)**", [markdown.value for markdown in reply.markdown])

    def test_answer_without_citation_is_warned(self):
        app = ask(open_page(FixedChat("Hai ngày.")))

        reply = assistant_messages(app)[0]
        self.assertEqual([warning.value for warning in reply.warning], [NO_CITATION_WARNING])
        self.assertNotIn("**Nguồn (1)**", [markdown.value for markdown in reply.markdown])

    def test_input_is_locked_while_answering(self):
        app = ask(open_page(FixedChat("Hai ngày [1].")))

        self.assertEqual(app.chat_input[0].proto.submit_mode, app.chat_input[0].proto.SUBMIT_MODE_DISABLE)


class SmallTalkViewTest(unittest.TestCase):
    def test_small_talk_shows_reply_without_warning_sources_or_chart(self):
        reply_text = "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu."
        chat = ScriptedChat(["SOCIAL", "NEUTRAL", reply_text])
        app = ask(open_page(chat), "hi")

        self.assertEqual(app.exception, [])
        reply = assistant_messages(app)[0]
        markdown_values = [markdown.value for markdown in reply.markdown]
        self.assertEqual(markdown_values[0], reply_text)
        self.assertNotIn("**Nguồn", "\n".join(markdown_values))
        self.assertEqual([warning.value for warning in reply.warning], [])
        self.assertEqual(len(app.get("vega_lite_chart")), 0)
        self.assertNotIn(FULL_TEXT_BUTTON, [button.label for button in app.button])
        self.assertIn("Hữu ích", [button.label for button in app.button])
        self.assertIn("Chưa đúng", [button.label for button in app.button])
        self.assertIn("Làm tiếp", "\n".join(markdown_values))


class FailureTest(unittest.TestCase):
    def test_ollama_error_shows_no_technical_word(self):
        failure = OllamaError("Không kết nối được Ollama.", hint="ollama serve")
        app = ask(open_page(FailingChat(failure)))

        reply = assistant_messages(app)[0]
        self.assertEqual([error.value for error in reply.error], [SERVICE_ERROR])
        self.assertEqual(app.exception, [])

    def test_failure_keeps_earlier_exchanges(self):
        app = ask(open_page(AnswerThenFail()), "câu 1")
        ask(app, "câu 2")

        replies = assistant_messages(app)
        self.assertEqual(replies[0].markdown[0].value, "Hai ngày [1].")
        self.assertEqual(len(replies[1].error), 1)

    def test_unexpected_error_shows_generic_message(self):
        with self.assertLogs("ui.services.exchange_flow", level="ERROR"):
            app = ask(open_page(FailingChat(RuntimeError("boom"))))

        reply = assistant_messages(app)[0]
        self.assertEqual([error.value for error in reply.error], [SERVICE_ERROR])

    def test_store_emptied_after_opening_is_not_an_error(self):
        app = ask(open_page(FailingChat(EmptyIndexError())))

        reply = assistant_messages(app)[0]
        self.assertEqual([info.value for info in reply.info], [EMPTY_INDEX_MESSAGE])
        self.assertEqual(len(app.error), 0)


LONG_TEXT = "Điều khoản dài. " * 40 + "CÂU CUỐI CỦA ĐOẠN."


def long_chunk_table():
    table = memory_table()
    replace_source(table, [make_chunk(0, LONG_TEXT)], [vector_at_rank(0)])
    return table


def full_text_buttons(app):
    return [button for button in app.button if button.label == FULL_TEXT_BUTTON]


class FullSourceTest(unittest.TestCase):
    def test_excerpt_is_cut_and_the_button_shows_the_whole_chunk(self):
        app = ask(open_page(FixedChat("Có điều khoản [1]."), table=long_chunk_table()))
        self.assertNotIn("CÂU CUỐI CỦA ĐOẠN.", assistant_messages(app)[0].caption[0].value)

        full_text_buttons(app)[0].click().run()

        shown = [element.value for element in app.text]     # plain text: "$" or "~" in prose stay as typed
        self.assertIn(LONG_TEXT, shown)

    def test_table_chunk_is_shown_as_markdown(self):
        table_text = "| Mục | Giá |\n|---|---|\n| Phí | 100$ |"
        table = memory_table()
        chunk = dataclasses.replace(make_chunk(0, table_text), element_kinds=("table",))
        replace_source(table, [chunk], [vector_at_rank(0)])
        app = ask(open_page(FixedChat("Phí 100$ [1]."), table=table))

        full_text_buttons(app)[0].click().run()

        self.assertIn(table_text, [element.value for element in app.markdown])

    def test_dialog_does_not_reopen_on_the_next_run(self):
        app = ask(open_page(FixedChat("Có điều khoản [1]."), table=long_chunk_table()))
        full_text_buttons(app)[0].click().run()

        app.run()

        self.assertNotIn(LONG_TEXT, [element.value for element in app.markdown])
        self.assertNotIn(LONG_TEXT, [element.value for element in app.text])

    def test_each_source_of_each_answer_has_its_own_button(self):
        app = open_page(FixedChat("Có điều khoản [1]."), table=long_chunk_table())
        ask(app, "câu 1")
        ask(app, "câu 2")

        keys = {button.key for button in full_text_buttons(app)}
        self.assertEqual(len(keys), 2)
        self.assertEqual(app.exception, [])


class LogTest(unittest.TestCase):
    def test_answer_is_logged(self):
        log_path = temporary_log_path()

        ask(open_page(FixedChat("Hai ngày [1]."), log_path=log_path))

        [record] = read_lines(log_path)
        self.assertEqual((record["type"], record["channel"]), ("answer", "ui"))
        self.assertEqual((record["question"], record["answer"]), (QUESTION, "Hai ngày [1]."))

    def test_rating_is_logged_with_the_answer_id(self):
        log_path = temporary_log_path()
        app = ask(open_page(FixedChat("Hai ngày [1]."), log_path=log_path))
        [answer] = read_lines(log_path)

        app.button(key=f"rate-up-{answer['id']}").click().run()
        app.button(key=f"rate-down-{answer['id']}").click().run()

        logged = read_lines(log_path)
        first_rating, second_rating = logged[1], logged[2]
        self.assertEqual((first_rating["type"], first_rating["id"]), ("rating", answer["id"]))
        self.assertEqual([first_rating["rating"], second_rating["rating"]], ["up", "down"])

    def test_rating_stays_with_its_answer_after_the_next_question(self):
        log_path = temporary_log_path()
        app = open_page(FixedChat("Hai ngày [1]."), log_path=log_path)
        ask(app, "câu 1")
        ask(app, "câu 2")
        first_answer = read_lines(log_path)[0]

        app.button(key=f"rate-up-{first_answer['id']}").click().run()

        answer, _second_answer, rating = read_lines(log_path)
        self.assertEqual(rating["id"], answer["id"])
        self.assertEqual(len([button for button in app.button if button.label == "Hữu ích"]), 2)

    def test_not_found_answer_can_be_rated(self):
        app = ask(open_page(FixedChat(NOT_FOUND)))

        self.assertEqual(len([button for button in app.button if button.label == "Hữu ích"]), 1)

    def test_error_is_logged_without_rating_buttons(self):
        log_path = temporary_log_path()
        failure = OllamaError("Không kết nối được Ollama.")

        app = ask(open_page(FailingChat(failure), log_path=log_path))

        [record] = read_lines(log_path)
        self.assertEqual(record["error"], "Không kết nối được Ollama.")
        self.assertEqual([button for button in app.button if button.label in ("Hữu ích", "Chưa đúng")], [])


class StoreTest(unittest.TestCase):
    def test_sidebar_leaves_document_information_to_the_library(self):
        files_table = memory_files_table()
        save_status(files_table, make_status(source="data/b.pdf", status="no_text", reason="không có chữ"))

        app = open_page(FixedChat(""), files_table=files_table)

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.sidebar.expander), 0)
        self.assertEqual(len(app.sidebar.caption), 0)

    def test_empty_store_is_an_empty_state(self):
        app = open_page(FixedChat(""), table=empty_table())

        self.assertEqual([info.value for info in app.main.info], [EMPTY_INDEX_MESSAGE])
        self.assertTrue(app.chat_input[0].proto.disabled)
        self.assertEqual(len(app.error), 0)

    def test_qdrant_down_shows_no_technical_word(self):
        table, files_table = unreachable_store()

        app = open_page(FixedChat(""), table=table, files_table=files_table)

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])


def example_buttons(app):
    return [button for button in app.button if (button.key or "").startswith("example-")]


class StartScreenTest(unittest.TestCase):
    def test_example_question_is_made_from_a_stored_document_and_asked_on_click(self):
        chat = FixedChat("Hai ngày [1].")
        app = open_page(chat)

        [example] = example_buttons(app)
        self.assertIn("“Tiêu đề”", example.label)
        example.click().run()

        self.assertEqual(app.chat_message[0].markdown[0].value, example.label)
        self.assertEqual(len(assistant_messages(app)), 1)
        self.assertEqual(example_buttons(app), [])

    def test_clicked_question_is_asked_once(self):
        chat = FixedChat("Hai ngày [1].")
        app = open_page(chat)
        example_buttons(app)[0].click().run()

        app.run()

        self.assertEqual(len(assistant_messages(app)), 1)

    def test_start_screen_has_only_the_hero_question_box(self):
        app = open_page(FixedChat("Hai ngày [1]."))

        self.assertEqual(len(app.chat_input), 0)
        self.assertEqual(len(app.text_input), 1)

        ask(app, QUESTION)

        self.assertEqual(len(app.chat_input), 1)

    def test_empty_store_points_to_the_library_page(self):
        from ui.components.start_screen import EMPTY_STORE_TIP
        app = open_page(FixedChat(""), table=empty_table())

        self.assertIn(EMPTY_STORE_TIP, [element.value for element in app.markdown])

    def test_new_chat_brings_the_start_screen_back(self):
        app = ask(open_page(FixedChat("Hai ngày [1].")))

        app.button(key=NEW_CHAT_KEY).click().run()

        self.assertEqual(len(app.chat_message), 0)
        self.assertEqual(len(example_buttons(app)), 1)


def table_store():
    table = memory_table()
    text = "| Căn | Giá |\n|---|---|\n| A | 10 |\n| B | 20 |"
    chunk = dataclasses.replace(make_chunk(0, text), element_kinds=("table",))
    replace_source(table, [chunk], [vector_at_rank(0)])
    return table


class OneChunkRetriever:
    """Returns only the first part of a table, as top-k retrieval may do."""
    def __init__(self, chunk):
        self.chunk = chunk

    def invoke(self, question):
        from retrieval.retriever import chunk_to_document
        return [chunk_to_document(self.chunk)]


def suggestion_buttons(app):
    return [button for button in app.button if (button.key or "").startswith("near-")]


def page_with_pending_question_stopped(api):
    from unittest.mock import patch

    import streamlit as st

    import ui.views.chat as chat_module
    from generation.answer import Answer
    from generation.prompt import NOT_FOUND
    from tests.store_fakes import make_chunk
    from ui.services.api_types import Exchange
    from ui.state.session import HISTORY_KEY, PENDING_KEY

    chunk = make_chunk(0, "Nội dung.")
    answer = Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=(chunk,))
    exchange = Exchange(question="Câu cũ", record_id="rec-old", answer=answer)
    st.session_state[HISTORY_KEY] = [exchange]
    st.session_state[PENDING_KEY] = "Câu mới"

    def stop_run(*args, **kwargs):
        st.stop()

    with patch.object(chat_module, "render_new_exchange", side_effect=stop_run):
        chat_module.render_chat(api, lambda: None)


def page_suggestion_callbacks():
    import streamlit as st

    from ui.components.suggested_question import queue_suggestion
    from ui.state.session import PENDING_KEY, WAITING_KEY, queue_question

    st.session_state[WAITING_KEY] = ["wait-1"]
    queue_suggestion("Câu gợi ý")
    st.session_state["pending_while_waiting"] = st.session_state.get(PENDING_KEY)
    queue_question("Câu bình thường")
    st.session_state["queued_while_waiting"] = st.session_state.get(PENDING_KEY)
    st.session_state[PENDING_KEY] = None
    st.session_state[WAITING_KEY] = []
    queue_suggestion("Câu gợi ý")
    st.session_state["pending_when_idle"] = st.session_state.get(PENDING_KEY)


class NotFoundThenFail:
    model = "fake-chat"

    def __init__(self):
        self.calls = 0

    def invoke(self, messages):
        routed = route_reply(messages)
        if routed is not None:
            return routed
        self.calls += 1
        if self.calls > 1:
            raise OllamaError("Không kết nối được Ollama.")
        return AIMessage(content=NOT_FOUND)


def page_with_raising_second_ask():
    from unittest.mock import patch

    import streamlit as st

    from generation.prompt import NOT_FOUND
    from tests.store_fakes import memory_files_table, stored_table
    from tests.test_answer import FixedChat
    from tests.test_ask import temporary_log_path
    from tests.test_retriever import retriever_for
    from ui.services.api_client import ApiClient
    from ui.views.chat import render_chat

    api = ApiClient(table=stored_table(), files_table=memory_files_table(),
                    retriever=retriever_for(stored_table()), chat=FixedChat(NOT_FOUND),
                    log_path=temporary_log_path())
    original_ask = ApiClient.ask

    def flaky_ask(self, *args, **kwargs):
        if st.session_state.get("asked_once"):
            raise RuntimeError("boom")
        st.session_state["asked_once"] = True
        return original_ask(self, *args, **kwargs)

    with patch.object(ApiClient, "ask", flaky_ask):
        render_chat(api, lambda: None)


def page_stopped_before_ask(api):
    from unittest.mock import patch

    import streamlit as st

    import ui.views.chat as chat_module
    from generation.answer import Answer
    from generation.prompt import NOT_FOUND
    from tests.store_fakes import make_chunk
    from ui.services.api_types import Exchange
    from ui.state.session import HISTORY_KEY, PENDING_KEY

    if "history" not in st.session_state:
        chunk = make_chunk(0, "Nội dung.")
        answer = Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=(chunk,))
        st.session_state[HISTORY_KEY] = [
            Exchange(question="Câu cũ", record_id="rec-old", answer=answer)
        ]
        st.session_state[PENDING_KEY] = "Câu mới"
    if not st.session_state.get("stopped_before_ask"):
        st.session_state["stopped_before_ask"] = True

        def stop_run(*args, **kwargs):
            st.stop()

        with patch.object(chat_module, "render_new_exchange", side_effect=stop_run):
            chat_module.render_chat(api, lambda: None)
        return
    chat_module.render_chat(api, lambda: None)


def page_stopped_at_consumption(api):
    from unittest.mock import patch

    import streamlit as st

    import ui.components.exchange as exchange_module
    from ui.state.session import HISTORY_KEY, PENDING_KEY

    if "history" not in st.session_state:
        st.session_state[HISTORY_KEY] = []
        st.session_state[PENDING_KEY] = "Câu mới"
    if not st.session_state.get("stopped_at_consumption"):
        st.session_state["stopped_at_consumption"] = True

        def stop_run():
            st.stop()

        with patch.object(exchange_module, "take_question", side_effect=stop_run):
            from ui.views.chat import render_chat
            render_chat(api, lambda: None)
        return
    from ui.views.chat import render_chat
    render_chat(api, lambda: None)


def page_with_seeded_pending(api):
    import streamlit as st

    from ui.state.session import PENDING_KEY
    from ui.views.chat import render_chat

    if not st.session_state.get("pending_seeded"):
        st.session_state["pending_seeded"] = True
        st.session_state[PENDING_KEY] = "Câu chờ"
    render_chat(api, lambda: None)


def page_recording_pending_during_ask(api):
    from unittest.mock import patch

    import streamlit as st

    from ui.services.api_client import ApiClient
    from ui.state.session import PENDING_KEY
    from ui.views.chat import render_chat

    st.session_state[PENDING_KEY] = "Câu chờ"
    original_ask = ApiClient.ask

    def recording_ask(self, *args, **kwargs):
        st.session_state["pending_during_ask"] = st.session_state.get(PENDING_KEY)
        return original_ask(self, *args, **kwargs)

    with patch.object(ApiClient, "ask", recording_ask):
        render_chat(api, lambda: None)


def page_with_raising_pending_ask(api):
    from unittest.mock import patch

    import streamlit as st

    from ui.services.api_client import ApiClient
    from ui.state.session import PENDING_KEY
    from ui.views.chat import render_chat

    if not st.session_state.get("pending_seeded"):
        st.session_state["pending_seeded"] = True
        st.session_state[PENDING_KEY] = "Câu chờ"

    def raising_ask(self, *args, **kwargs):
        st.session_state["ask_calls"] = st.session_state.get("ask_calls", 0) + 1
        raise RuntimeError("boom")

    with patch.object(ApiClient, "ask", raising_ask):
        render_chat(api, lambda: None)


def library_api():
    return ApiClient(table=stored_table(), files_table=memory_files_table(),
                     retriever=retriever_for(stored_table()), chat=FixedChat(NOT_FOUND),
                     log_path=temporary_log_path())


def user_questions(app):
    return [message.markdown[0].value for message in app.chat_message if message.name == "user"]


class PendingQuestionRaceTest(unittest.TestCase):
    def test_run_stopped_after_history_leaves_question_for_the_next_run(self):
        app = AppTest.from_function(page_stopped_before_ask, args=(library_api(),)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state.get(PENDING_KEY), "Câu mới")
        buttons = suggestion_buttons(app)
        self.assertEqual(len(buttons), 1)
        self.assertTrue(buttons[0].disabled)

        app = app.run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state.get(PENDING_KEY))
        self.assertEqual(user_questions(app), ["Câu cũ", "Câu mới"])

    def test_run_stopped_at_consumption_releases_wait_and_keeps_question(self):
        app = AppTest.from_function(page_stopped_at_consumption, args=(library_api(),)).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state.get(PENDING_KEY), "Câu mới")
        self.assertEqual(app.session_state.get(WAITING_KEY, []), [])

        app = app.run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state.get(PENDING_KEY))
        self.assertEqual(user_questions(app), ["Câu mới"])

    def test_typed_question_does_not_use_or_remove_pending_question(self):
        app = open_page(FixedChat("Hai ngày [1]."))
        ask(app, "Câu đầu")
        app.session_state[PENDING_KEY] = "Câu chờ"

        app = ask(app, "Câu gõ")

        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), ["Câu đầu", "Câu gõ"])
        self.assertEqual(app.session_state.get(PENDING_KEY), "Câu chờ")

        app = app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(user_questions(app), ["Câu đầu", "Câu gõ", "Câu chờ"])

    def test_pending_question_is_removed_before_ask_starts(self):
        chat = FixedChat("Hai ngày [1].")
        api = ApiClient(table=stored_table(), files_table=memory_files_table(),
                        retriever=retriever_for(stored_table()), chat=chat,
                        log_path=temporary_log_path())
        app = AppTest.from_function(page_recording_pending_during_ask, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state["pending_during_ask"])
        self.assertIsNone(app.session_state.get(PENDING_KEY))
        self.assertEqual(user_questions(app), ["Câu chờ"])
        self.assertEqual(len(chat.sent), 1)

    def test_raising_ask_does_not_ask_pending_question_again(self):
        api = library_api()
        app = AppTest.from_function(page_with_raising_pending_ask, args=(api,)).run()

        self.assertTrue(app.exception)
        self.assertIsNone(app.session_state.get(PENDING_KEY))
        self.assertEqual(app.session_state.get(WAITING_KEY, []), [])
        self.assertEqual(app.session_state["ask_calls"], 1)

        app = app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.session_state["ask_calls"], 1)

    def test_empty_store_discards_pending_question(self):
        api = ApiClient(table=empty_table(), files_table=memory_files_table(), chat=FixedChat(""),
                        log_path=temporary_log_path())
        app = AppTest.from_function(page_with_seeded_pending, args=(api,)).run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state.get(PENDING_KEY))


class NotFoundSuggestionTest(unittest.TestCase):
    def test_pending_question_disables_history_suggestion_buttons_before_waiting_starts(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table(),
                        retriever=retriever_for(stored_table()), chat=FixedChat(NOT_FOUND),
                        log_path=temporary_log_path())
        app = AppTest.from_function(page_with_pending_question_stopped, args=(api,)).run()

        buttons = suggestion_buttons(app)
        self.assertEqual(len(buttons), 1)
        self.assertTrue(buttons[0].disabled)

    def test_waiting_questions_disable_history_suggestion_buttons(self):
        app = ask(open_page(FixedChat(NOT_FOUND)))
        self.assertFalse(suggestion_buttons(app)[0].disabled)

        app.session_state["waiting_questions"] = ["wait-1"]
        app.run()

        self.assertEqual(app.exception, [])
        buttons = suggestion_buttons(app)
        self.assertEqual(len(buttons), 1)
        self.assertTrue(buttons[0].disabled)

    def test_suggestion_callback_ignores_clicks_while_waiting_but_queue_question_still_works(self):
        app = AppTest.from_function(page_suggestion_callbacks).run()

        self.assertEqual(app.exception, [])
        self.assertIsNone(app.session_state["pending_while_waiting"])
        self.assertEqual(app.session_state["queued_while_waiting"], "Câu bình thường")
        self.assertEqual(app.session_state["pending_when_idle"], "Câu gợi ý")

    def test_history_suggestion_buttons_are_enabled_again_after_an_answer(self):
        app = ask(open_page(FixedChat(NOT_FOUND)))
        suggestion_buttons(app)[0].click().run()

        self.assertEqual(app.exception, [])
        questions = [message.markdown[0].value for message in app.chat_message if message.name == "user"]
        self.assertEqual(questions, [QUESTION, "Nội dung chính của “Tiêu đề” là gì?"])
        buttons = suggestion_buttons(app)
        self.assertEqual(len(buttons), 2)
        self.assertTrue(all(not button.disabled for button in buttons))

    def test_history_suggestion_buttons_are_enabled_again_after_an_error(self):
        app = ask(open_page(NotFoundThenFail()))
        suggestion_buttons(app)[0].click().run()

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.error), 1)
        buttons = suggestion_buttons(app)
        self.assertEqual(len(buttons), 1)
        self.assertFalse(buttons[0].disabled)

    def test_raising_ask_recovers_and_enables_history_suggestion_buttons(self):
        app = ask(AppTest.from_function(page_with_raising_second_ask).run())
        with self.assertLogs("ui.views.chat", level="ERROR"):
            app = suggestion_buttons(app)[0].click().run()

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [SERVICE_ERROR])
        buttons = suggestion_buttons(app)
        self.assertEqual(len(buttons), 1)
        self.assertFalse(buttons[0].disabled)

        app.run()

        self.assertEqual(app.exception, [])
        self.assertEqual([error.value for error in app.error], [])


class NextStepTest(unittest.TestCase):
    def test_not_found_offers_the_nearest_document(self):
        app = ask(open_page(FixedChat(NOT_FOUND)))

        nearest = [button for button in app.button if (button.key or "").startswith("near-")]
        self.assertEqual([button.label for button in nearest], ["Tiêu đề"])
        nearest[0].click().run()

        questions = [message.markdown[0].value for message in app.chat_message if message.name == "user"]
        self.assertEqual(questions[-1], "Nội dung chính của “Tiêu đề” là gì?")

    def test_cited_table_can_be_drawn(self):
        app = ask(open_page(FixedChat("Giá 10 và 20 [1]."), table=table_store()))

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.get("vega_lite_chart")), 1)

    def test_chart_request_draws_the_table_even_when_the_model_cites_nothing(self):
        app = ask(open_page(FixedChat(NOT_FOUND), table=table_store()), "vẽ biểu đồ giá theo căn")

        self.assertEqual(len(app.get("vega_lite_chart")), 1)

    def test_chart_loads_every_part_of_the_table_from_the_document(self):
        header = "| Tháng | Thu |\n|---|---|\n"
        first = dataclasses.replace(make_chunk(0, header + "\n".join(
            f"| Tháng {month} | {month * 10} |" for month in range(1, 9))),
            element_kinds=("table",), table_id="data/a.pdf#table-1", table_part=0)
        second = dataclasses.replace(make_chunk(1, header + "\n".join(
            f"| Tháng {month} | {month * 10} |" for month in range(9, 13))),
            element_kinds=("table",), table_id="data/a.pdf#table-1", table_part=1,
            pages=(2,))
        table = memory_table()
        replace_source(table, [first, second], [vector_at_rank(0), vector_at_rank(1)])
        app = ask(open_page(FixedChat("Tháng 1 là 10 [1]."), table=table,
                            retriever=OneChunkRetriever(first)))

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.get("vega_lite_chart")), 1)
        self.assertEqual(len(app.selectbox), 0)

    def test_answer_without_table_has_no_chart(self):
        app = ask(open_page(FixedChat("Hai ngày [1].")))

        self.assertEqual(len(app.get("vega_lite_chart")), 0)


if __name__ == "__main__":
    unittest.main()


def page_with_library(api):
    import streamlit as st

    from ui.views.chat import render_chat

    def open_library():
        st.session_state["opened"] = "library"

    render_chat(api, open_library)


class InterfaceTest(unittest.TestCase):
    def test_hero_question_box_asks_the_typed_question(self):
        from ui.components.start_screen import HERO_BUTTON
        chat = FixedChat("Hai ngày [1].")
        app = open_page(chat)

        app.text_input(key="hero-question-input").set_value("Làm tại nhà mấy ngày?")
        [submit] = [button for button in app.button if button.label == HERO_BUTTON]
        submit.click()
        submit.run()

        self.assertEqual(app.exception, [])
        self.assertEqual(len(chat.sent), 1)
        self.assertEqual(len(assistant_messages(app)), 1)

    def test_summary_card_opens_the_library(self):
        table = stored_table()
        files = memory_files_table()
        app = AppTest.from_function(page_with_library, args=(ApiClient(table=table, files_table=files),)).run()

        app.button(key="home-action-1").click().run()
        self.assertEqual(app.session_state["opened"], "library")
        self.assertNotIn("home-action-2", [button.key for button in app.button])

    def test_next_step_buttons_open_the_library(self):
        api = ApiClient(table=stored_table(), files_table=memory_files_table(),
                        retriever=retriever_for(stored_table()), chat=FixedChat("Hai ngày [1]."),
                        log_path=temporary_log_path())
        app = AppTest.from_function(page_with_library, args=(api,)).run()
        ask(app, QUESTION)

        [summary] = [button for button in app.button if button.label == "Chọn tài liệu để tóm tắt"]
        summary.click().run()

        self.assertEqual(app.session_state["opened"], "library")
        self.assertNotIn("Lập báo cáo so sánh", [button.label for button in app.button])

    def test_answer_has_a_copy_button_with_a_plain_http_fallback(self):
        from ui.components.exchange import copy_html
        app = ask(open_page(FixedChat("Hai ngày [1].")))

        self.assertTrue(any("Sao chép" in element.value for element in app.html))
        markup = copy_html("Hai ngày [1].", "r1")
        self.assertIn("navigator.clipboard", markup)
        self.assertIn("execCommand('copy')", markup)
        self.assertIn(base64.b64encode("Hai ngày [1].".encode()).decode(), markup)

    def test_source_card_has_full_text_and_disabled_download_when_file_is_missing(self):
        from ui.components.sources import FILE_MISSING_NOTE
        app = ask(open_page(FixedChat("Hai ngày [1].")))

        reply = assistant_messages(app)[0]
        self.assertTrue(any(button.label == "Xem đoạn gốc" for button in reply.button))
        [download] = [button for button in reply.button if button.label == "Tải file gốc"]
        self.assertTrue(download.disabled)
        self.assertIn(FILE_MISSING_NOTE, [caption.value for caption in app.caption])

    def test_source_download_loads_the_file_only_when_clicked(self):
        chunk = dataclasses.replace(make_chunk(0, "Đoạn nguồn."), source="data/a.pdf")
        calls = []

        def fake_download_page(chunk, calls):
            from ui.components.sources import render_sources

            def load(source):
                calls.append(source)
                return b"PDF"

            render_sources([(1, chunk)], "r1", {}, load)

        app = AppTest.from_function(fake_download_page, args=(chunk, calls)).run()
        self.assertEqual(calls, [])
        [download] = app.get("download_button")
        self.assertEqual(download.label, "Tải file gốc")
        self.assertFalse(download.disabled)
        self.assertTrue(download.proto.deferred_file_id)
        self.assertEqual(calls, [])

    def test_source_download_reads_a_replaced_file_again(self):
        from ui.components.sources import load_file_data
        contents = {"data/a.pdf": b"old"}

        def load(source):
            return contents[source]

        self.assertEqual(load_file_data(load, "data/a.pdf"), b"old")
        contents["data/a.pdf"] = b"new"
        self.assertEqual(load_file_data(load, "data/a.pdf"), b"new")

    def test_source_download_reports_when_file_disappeared_before_click(self):
        from ui.components.sources import load_file_data

        with self.assertRaises(FileNotFoundError):
            load_file_data(lambda source: None, "data/a.pdf")

    def test_missing_source_button_recovers_when_file_is_restored(self):
        chunk = dataclasses.replace(make_chunk(0, "Đoạn nguồn."), source="data/a.pdf")
        state = {"exists": False}

        def fake_download_page(chunk, state):
            from ui.components.sources import render_sources

            def load(source):
                return b"PDF"

            def exists(source):
                return state["exists"]

            render_sources([(1, chunk)], "r1", {}, load, exists)

        app = AppTest.from_function(fake_download_page, args=(chunk, state)).run()
        from ui.components.sources import FILE_MISSING_NOTE
        self.assertEqual(app.get("download_button"), [])
        [missing] = [button for button in app.button if button.label == "Tải file gốc"]
        self.assertTrue(missing.disabled)
        self.assertIn(FILE_MISSING_NOTE, [caption.value for caption in app.caption])

        state["exists"] = True
        app.run()

        [download] = app.get("download_button")
        self.assertFalse(download.disabled)
        self.assertNotIn(FILE_MISSING_NOTE, [caption.value for caption in app.caption])

    def test_table_excerpt_does_not_show_markdown_separator_rows(self):
        from ui.components.sources import source_excerpt
        table = dataclasses.replace(make_chunk(0, "| Khoản | Số tiền |\n|---|---|\n| Đặt cọc | 36.000.000 |"),
                                    element_kinds=("table",))

        preview = source_excerpt(table)

        self.assertNotIn("---", preview)
        self.assertIn("Khoản", preview)
        self.assertIn("36.000.000", preview)


if __name__ == "__main__":
    unittest.main()


def two_table_store():
    table = memory_table()
    first_text = "| Mục | Page1 |\n|---|---|\n| A | 1 |\n| B | 2 |"
    second_text = "| Mục | Page5 |\n|---|---|\n| C | 10 |\n| D | 20 |"
    first = dataclasses.replace(make_chunk(0, first_text), element_kinds=("table",),
                                table_id="data/a.pdf#table-1", table_part=0)
    second = dataclasses.replace(make_chunk(1, second_text), element_kinds=("table",),
                                 table_id="data/a.pdf#table-2", table_part=0, pages=(5,))
    paragraph = dataclasses.replace(make_chunk(2, "Đoạn văn mô tả hợp đồng."), pages=(5,))
    replace_source(table, [first, second, paragraph], [vector_at_rank(0), vector_at_rank(1), vector_at_rank(2)])
    return table, first, second, paragraph


class OneExactChunkRetriever:
    def __init__(self, chunk):
        self.chunk = chunk

    def invoke(self, question):
        from retrieval.retriever import chunk_to_document
        return [chunk_to_document(self.chunk)]


def chart_specs(app):
    import json
    return [json.loads(chart.proto.spec) for chart in app.get("vega_lite_chart")]


class CitedTableTest(unittest.TestCase):
    def test_answer_citing_a_table_draws_that_logical_table_only(self):
        table, _first, second, _paragraph = two_table_store()
        app = ask(open_page(FixedChat("Bảng cuối [1]."), table=table,
                            retriever=OneExactChunkRetriever(second)))

        specs = chart_specs(app)

        self.assertEqual(app.exception, [])
        self.assertEqual(len(specs), 1)
        self.assertIn("Page5", str(specs[0]))
        self.assertNotIn("Page1", str(specs[0]))

    def test_answer_citing_a_paragraph_does_not_draw_an_unrelated_table(self):
        table, _first, _second, paragraph = two_table_store()
        app = ask(open_page(FixedChat("Đoạn văn [1]."), table=table,
                            retriever=OneExactChunkRetriever(paragraph)))

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.get("vega_lite_chart")), 0)
