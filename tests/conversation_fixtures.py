import tempfile
from pathlib import Path

from langchain_core.messages import AIMessage

from conversations.service import ConversationService
from conversations.settings import DemoUser
from conversations.store import ConversationStore
from tests.chat_fakes import route_reply
from tests.store_fakes import make_chunk, memory_files_table, vector_at_rank
from tests.test_ask import temporary_log_path
from tests.test_retriever import retriever_for
from ui.services.api_client import ApiClient
from ui.services.conversation_service import ConversationClient

USERS = (DemoUser("user-a", "Người A"), DemoUser("user-b", "Người B"))


def temporary_db_path():
    return Path(tempfile.mkdtemp()) / "conversations.sqlite3"


def make_conversation_client(path=None):
    service = ConversationService(ConversationStore(path or temporary_db_path()), USERS)
    return ConversationClient(service)


class RecordingChat:
    model = "fake-chat"

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def invoke(self, messages):
        routed = route_reply(messages)
        if routed is not None:
            return routed
        self.sent.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return AIMessage(content=reply)


class RecordingRetriever:
    def __init__(self, table):
        self.base = retriever_for(table)
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return self.base.invoke(query)


def make_api(table, chat, conversations=None, retriever=None, log_path=None, files_table=None):
    return ApiClient(
        table=table,
        files_table=files_table or memory_files_table(),
        retriever=retriever or retriever_for(table),
        chat=chat,
        log_path=log_path or temporary_log_path(),
        conversations=conversations,
    )


def stored_table_with_texts():
    from tests.store_fakes import memory_table, replace_source
    table = memory_table()
    chunks = [make_chunk(0, "Nhân viên làm việc tại nhà hai ngày mỗi tuần."),
              make_chunk(1, "Điều khoản phạt là 5 triệu đồng mỗi ngày.")]
    replace_source(table, chunks, [vector_at_rank(0), vector_at_rank(1)])
    return table
