"""Shared helpers for conversation UI AppTest files."""
import dataclasses
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
from streamlit.testing.v1 import AppTest

from conversations.service import ConversationService
from conversations.settings import DemoUser
from conversations.store import ConversationStore
from ingestion.store import replace_source
from retrieval.retriever import chunk_to_document
from tests.conversation_fixtures import RecordingChat, RecordingRetriever, make_api
from tests.store_fakes import make_chunk, memory_files_table, memory_table, vector_at_rank
from tests.test_ask import temporary_log_path
from tests.test_retriever import retriever_for
from ui.services.api_client import ApiClient
from ui.services.conversation_service import ConversationClient

USERS = (DemoUser("user-a", "Nguyễn Văn An"), DemoUser("user-b", "Trần Thị Bình"))
USER_SELECT_KEY = "demo-user-select"
CONVERSATION_KEY = "conversation_id"
USER_KEY = "user_id"
SEARCH_KEY = "conversation-search"
RENAME_KEY = "rename-conversation"
RENAME_INPUT_KEY = "rename-title-input"
RENAME_SAVE_KEY = "rename-save"
RENAME_CANCEL_KEY = "rename-cancel"
DELETE_KEY = "delete-conversation"
DELETE_CONFIRM_KEY = "delete-confirm"
DELETE_CANCEL_KEY = "delete-cancel"
WAITING_KEY = "waiting_questions"
STILL_ANSWERING_TEXT = "Đang trả lời…"
HERO_INPUT_KEY = "hero-question-input"
ORPHAN_NOTICE = "Hội thoại này không còn nữa. Câu hỏi của bạn vẫn được giữ ở ô bên dưới."


def conversation_key(conversation_id):
    return f"conversation-{conversation_id}"


def has_key(app, key):
    return any(getattr(element, "key", None) == key for element in app.button)


def chat_page(api):
    from ui.views.chat import render_chat

    def open_library():
        import streamlit as st
        st.session_state["opened"] = "library"

    render_chat(api, open_library)


def library_page(api):
    from ui.views.library import render_library

    def open_chat():
        import streamlit as st
        st.session_state["action"] = ("chat",)

    render_library(api, open_chat)


def app_navigation_harness(api):
    from unittest.mock import patch

    import streamlit as st

    import ui.app as app_module

    def fake_switch(page):
        targets = {"chat-page": "chat", "library-page": "library"}
        st.session_state["current_page"] = targets.get(page, "chat")

    with patch.object(app_module, "connect", return_value=api), \
            patch.object(app_module.st, "switch_page", side_effect=fake_switch), \
            patch.dict(app_module.PAGES, {"chat": "chat-page", "library": "library-page"},
                       clear=True):
        page = st.session_state.get("current_page", "library")
        if page == "chat":
            app_module.chat_view()
        else:
            app_module.library_view()


def ask(app, question):
    if app.chat_input:
        return app.chat_input[0].set_value(question).run()
    from ui.components.start_screen import HERO_BUTTON
    app.text_input(key=HERO_INPUT_KEY).set_value(question)
    [submit] = [button for button in app.button if button.label == HERO_BUTTON]
    submit.click()
    return submit.run()


def submit_hero(app):
    from ui.components.start_screen import HERO_BUTTON
    [submit] = [button for button in app.button if button.label == HERO_BUTTON]
    submit.click()
    return submit.run()


def user_questions(app):
    return [message.markdown[0].value for message in app.chat_message if message.name == "user"]


def assistant_replies(app):
    return [message for message in app.chat_message if message.name == "assistant"]


def all_ui_text(app):
    parts = []
    for group in (app.markdown, app.caption, app.error, app.info, app.warning, app.text):
        for element in group:
            parts.append(str(element.value))
    for button in app.button:
        parts.append(button.label)
    for message in app.chat_message:
        for element in message.markdown:
            parts.append(element.value)
    return "\n".join(parts)


def chart_data_rows(app, index):
    proto = app.get("vega_lite_chart")[index].proto
    table = pa.ipc.open_stream(pa.BufferReader(proto.data.data)).read_all()
    return [(row["label"], row["value"]) for row in table.to_pylist()]


def table_chunk(text, source="data/bang.pdf", title="Bảng doanh thu", table_id="data/bang.pdf#table-1", part=0):
    base = make_chunk(0, text)
    return dataclasses.replace(
        base, chunk_id=f"{source}#{part}", source=source, title=title, element_kinds=("table",),
        table_id=table_id, table_part=part,
    )


def build_env(path=None, replies=None, chunks=None, retriever=None):
    folder = Path(tempfile.mkdtemp())
    db_path = Path(path) if path else folder / "conversations.sqlite3"
    store = ConversationStore(db_path)
    conversations = ConversationClient(ConversationService(store, USERS))
    table = memory_table()
    if chunks is None:
        chunks = [make_chunk(0, "Nhân viên làm việc tại nhà hai ngày mỗi tuần."),
                  make_chunk(1, "Điều khoản phạt là 5 triệu đồng mỗi ngày.")]
    if chunks:
        replace_source(table, list(chunks), [vector_at_rank(index) for index in range(len(chunks))])
    chat = RecordingChat(list(replies if replies is not None else ["Đáp mẫu [1]."]))
    log_path = temporary_log_path()
    retriever = retriever or RecordingRetriever(table)
    api = make_api(table, chat, conversations, retriever=retriever, log_path=log_path)
    return SimpleNamespace(
        folder=folder, db_path=db_path, store=store, conversations=conversations, table=table,
        chat=chat, retriever=retriever, log_path=log_path, api=api, chunks=chunks,
    )


def reopen_api(env, chat=None, table=None, retriever=None, replies=None):
    conversations = ConversationClient(ConversationService(ConversationStore(env.db_path), USERS))
    table = table if table is not None else env.table
    chat = chat or RecordingChat(list(replies or ["Đáp mới [1]."]))
    return ApiClient(
        table=table,
        files_table=memory_files_table(),
        retriever=retriever or retriever_for(table),
        chat=chat,
        log_path=env.log_path,
        conversations=conversations,
    )


def open_chat_app(api):
    return AppTest.from_function(chat_page, args=(api,)).run()


def chat_page_with_answered_item(api, item, selected_id="", generation=0):
    import streamlit as st

    from ui.state.session import ANSWERED_KEY
    from ui.views.chat import render_chat

    st.session_state[ANSWERED_KEY] = [item]
    st.session_state["conversation_id"] = selected_id
    st.session_state["conversation_load_generation"] = generation

    def open_library():
        st.session_state["opened"] = "library"

    render_chat(api, open_library)


def chat_page_with_detached_box(api, exchange):
    import streamlit as st

    from ui.state.session import AnsweredExchange, answered_box, switch_account
    from ui.views.chat import render_chat

    old_box = answered_box()
    switch_account("user-b")
    old_box.append(AnsweredExchange(exchange, "", 0))

    def open_library():
        st.session_state["opened"] = "library"

    render_chat(api, open_library)


def library_summary_page(api, source):
    """A page whose only action is a library summary; stops right before settling it (fast-rerun cut)."""
    from unittest.mock import patch

    import streamlit as st

    import ui.views.library as library_module

    def open_chat():
        st.session_state["action"] = ("chat",)

    if st.button("Tóm tắt", key="go-summary"):
        def stop_before_settle():
            st.stop()

        with patch.object(library_module, "settle_answered", side_effect=stop_before_settle):
            library_module.summarize_into_history(api, source, open_chat)


def page_watcher_with_upload_dialog(item, dialog_open):
    from unittest.mock import patch

    import streamlit as st

    import ui.components.answer_watcher as watcher_module
    from ui.state.session import ANSWERED_KEY, UPLOAD_DIALOG_OPEN_KEY

    st.session_state[ANSWERED_KEY] = [item]
    st.session_state[UPLOAD_DIALOG_OPEN_KEY] = dialog_open
    reruns = []

    def fake_rerun(*args, **kwargs):
        reruns.append(True)

    with patch.object(watcher_module.st, "rerun", side_effect=fake_rerun):
        watcher_module.watch_for_answer()
    st.session_state["watcher_reruns"] = len(reruns)


def page_watcher_with_state(item, waiting, dialog_open):
    from unittest.mock import patch

    import streamlit as st

    import ui.components.answer_watcher as watcher_module
    from ui.state.session import ANSWERED_KEY, UPLOAD_DIALOG_OPEN_KEY, WAITING_KEY

    st.session_state[ANSWERED_KEY] = [] if item is None else [item]
    st.session_state[WAITING_KEY] = list(waiting)
    st.session_state[UPLOAD_DIALOG_OPEN_KEY] = dialog_open
    reruns = []

    def fake_rerun(*args, **kwargs):
        reruns.append(True)

    with patch.object(watcher_module.st, "rerun", side_effect=fake_rerun):
        watcher_module.watch_for_answer()
    st.session_state["watcher_reruns"] = len(reruns)


def page_no_users_summary_order():
    from unittest.mock import patch

    import streamlit as st

    import ui.views.library as library_module
    from ui.services.api_types import Exchange
    from ui.state.session import HISTORY_KEY

    calls = []

    class FakeSummaryApi:
        def demo_users(self):
            return ()

        def summarize(self, source):
            calls.append("summarize")
            exchange = Exchange(question="Tóm tắt", record_id="rec-summary", notice="Chưa có nội dung.")
            return exchange

    def fake_history():
        calls.append("history")
        return st.session_state.setdefault(HISTORY_KEY, [])

    def open_chat():
        calls.append("open_chat")
        st.session_state["action"] = ("chat",)

    with patch.object(library_module, "current_history", side_effect=fake_history):
        library_module.summarize_into_history(FakeSummaryApi(), "data/a.pdf", open_chat)
    st.session_state["summary_calls"] = calls
    st.session_state["summary_history_count"] = len(st.session_state[HISTORY_KEY])


def library_page_with_answered_item(api, item, selected_id="", generation=0):
    import streamlit as st

    from ui.state.session import ANSWERED_KEY
    from ui.views.library import render_library

    st.session_state[ANSWERED_KEY] = [item]
    st.session_state["conversation_id"] = selected_id
    st.session_state["conversation_load_generation"] = generation

    def open_chat():
        st.session_state["action"] = ("chat",)

    render_library(api, open_chat)


def library_page_with_stale_upload_flag(api):
    import streamlit as st

    from ui.state.session import UPLOAD_DIALOG_OPEN_KEY
    from ui.views.library import render_library

    st.session_state[UPLOAD_DIALOG_OPEN_KEY] = True

    def open_chat():
        st.session_state["action"] = ("chat",)

    render_library(api, open_chat)


def library_page_with_waiting(api, waiting):
    import streamlit as st

    from ui.state.session import WAITING_KEY
    from ui.views.library import render_library

    st.session_state[WAITING_KEY] = list(waiting)

    def open_chat():
        st.session_state["action"] = ("chat",)

    render_library(api, open_chat)


def library_page_counting_navigation(api):
    import streamlit as st

    from ui.views.library import render_library

    def open_chat():
        st.session_state["open_chat_calls"] = st.session_state.get("open_chat_calls", 0) + 1
        st.session_state["action"] = ("chat",)

    render_library(api, open_chat)


def page_waiting_handle_cleanup():
    from unittest.mock import patch

    import streamlit as st

    import ui.state.session as session

    handle = session.begin_waiting("Câu đầu")
    old_waiting = handle.waiting
    old_starting = handle.starting
    st.session_state[session.WAITING_KEY] = []
    st.session_state[session.STARTING_KEY] = {}
    with patch.object(session, "waiting_questions", side_effect=AssertionError("session_state read")), \
            patch.object(session, "starting_conversations", side_effect=AssertionError("session_state read")):
        session.end_waiting(handle)
        session.end_waiting(handle)
    st.session_state["old_waiting"] = list(old_waiting)
    st.session_state["old_starting"] = dict(old_starting)
    st.session_state["new_waiting"] = list(session.waiting_questions())
    st.session_state["new_starting"] = dict(session.starting_conversations())


def chat_page_with_waiting(api, waiting):
    import streamlit as st

    from ui.state.session import WAITING_KEY
    from ui.views.chat import render_chat

    st.session_state[WAITING_KEY] = list(waiting)

    def open_library():
        pass

    render_chat(api, open_library)


def chat_page_stopped_while_answering(api):
    """What the browser shows during the wait: the run stops where the answer would be computed."""
    from unittest.mock import patch

    import streamlit as st

    import ui.views.chat as chat_module

    def stop_run(*args, **kwargs):
        st.stop()

    with patch.object(chat_module, "render_new_exchange", side_effect=stop_run):
        chat_module.render_chat(api, lambda: None)


def chat_page_with_starting_conversation(api, title):
    """A rerun (another click) while the first question of a new conversation is still being answered."""
    from ui.state.session import begin_waiting
    from ui.views.chat import render_chat

    begin_waiting(title)
    render_chat(api, lambda: None)


def starting_rows(app):
    return [element.proto.body for element in app.sidebar.get("html") if "starting-chat" in element.proto.body]


def page_with_raising_ask():
    import streamlit as st

    from ui.components.exchange import render_new_exchange
    from ui.state.session import waiting_questions

    class RaisingApi:
        def ask(self, *args, **kwargs):
            st.session_state["waiting_during_ask"] = list(waiting_questions())
            raise RuntimeError("answer failed")

    render_new_exchange("Câu hỏi", [], {}, RaisingApi(), st.empty(), lambda: None,
                        user_id="user-a", conversation_id="")


def page_with_growing_answered_box(old_item, new_item):
    from unittest.mock import patch

    import streamlit as st

    import ui.state.session as session

    box = session.answered_box()
    box.append(old_item)
    original = session.add_transient

    def add_then_append(exchange, fallback=""):
        original(exchange, fallback)
        box.append(new_item)

    with patch.object(session, "add_transient", side_effect=add_then_append):
        session.settle_answered()
    st.session_state["remaining_box_records"] = [item.exchange.record_id for item in box]
    st.session_state["remaining_transient_records"] = [
        item.record_id for item in st.session_state.get("transient_exchanges", [])
    ]


def select_conversation(app, conversation_id):
    return app.button(key=conversation_key(conversation_id)).click().run()


class FixedRetriever:
    def __init__(self, chunks):
        self.chunks = tuple(chunks)
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return [chunk_to_document(chunk) for chunk in self.chunks]


def chart_table_selects(app):
    return [element for element in app.selectbox if element.key != USER_SELECT_KEY]


def fail_exchange_inserts(db_path):
    with ConversationStore(db_path).connection() as connection:
        connection.execute(
            "CREATE TRIGGER IF NOT EXISTS fail_exchanges BEFORE INSERT ON exchanges "
            "BEGIN SELECT RAISE(ABORT, 'sqlite write boom'); END")


def fail_question_inserts(db_path, question):
    literal = question.replace("'", "''")
    with ConversationStore(db_path).connection() as connection:
        connection.execute(
            "CREATE TRIGGER fail_question BEFORE INSERT ON exchanges "
            f"WHEN NEW.question = '{literal}' "
            "BEGIN SELECT RAISE(ABORT, 'sqlite write boom'); END")


def fail_rating_update(db_path, rating):
    literal = rating.replace("'", "''")
    with ConversationStore(db_path).connection() as connection:
        connection.execute(
            "CREATE TRIGGER fail_rating BEFORE UPDATE OF rating ON exchanges "
            f"WHEN NEW.rating = '{literal}' "
            "BEGIN SELECT RAISE(ABORT, 'rating update failed'); END")


def drop_rating_trigger(db_path):
    with ConversationStore(db_path).connection() as connection:
        connection.execute("DROP TRIGGER fail_rating")
