"""Shared chat fakes for tests that go through answer_question.

A fake chat has two faces: the bound chat (chat.bind_tools(...)) asks for
search_documents with the user's question by default, and the plain chat returns
the next scripted answer text. Directives script a specific query, a direct
reply, raw tool calls, or a failure of the bound call.
"""
from langchain_core.messages import AIMessage

from generation.document_search import SEARCH_TOOL_NAME

QUESTION_MARKER = "Câu hỏi: "


class Search:
    """Bound reply calling search_documents with this query."""

    def __init__(self, query):
        self.query = query


class DirectReply:
    """Bound reply answering directly, without a tool call."""

    def __init__(self, text):
        self.text = text


class ToolCalls:
    """Bound reply with these raw tool calls (each a dict with name, args, id)."""

    def __init__(self, calls):
        self.calls = list(calls)


class BoundError:
    """Raise this error from the bound call instead of replying."""

    def __init__(self, error):
        self.error = error


DIRECTIVES = (Search, DirectReply, ToolCalls, BoundError)


def question_of(messages):
    content = messages[-1]["content"]
    start = content.rfind(QUESTION_MARKER)
    if start < 0:
        return content
    return content[start + len(QUESTION_MARKER):]


def tool_call(name, args, call_id):
    return {"name": name, "args": args, "id": call_id}


def tool_call_message(calls):
    normalized = []
    for index, call in enumerate(calls, 1):
        normalized.append({
            "name": call["name"],
            "args": call.get("args", {}),
            "id": call.get("id") or f"call-{index}",
        })
    return AIMessage(content="", tool_calls=normalized)


class BoundChat:
    def __init__(self, chat):
        self.chat = chat

    def invoke(self, messages):
        messages = list(messages)
        self.chat.record(messages)
        self.chat.bound_sent.append(messages)
        return self.chat.bound_reply(messages)


class ChatFake:
    model = "fake-chat"

    def __init__(self):
        self.sent = []
        self.bound_sent = []
        self.plain_sent = []
        self.bound_tools = []

    def record(self, messages):
        self.sent.append(messages)

    def bind_tools(self, tools):
        self.bound_tools.append(tools)
        return BoundChat(self)

    def invoke(self, messages):
        messages = list(messages)
        self.record(messages)
        self.plain_sent.append(messages)
        return self.plain_reply(messages)

    def bound_reply(self, messages):
        raise NotImplementedError

    def plain_reply(self, messages):
        raise NotImplementedError


class FixedChat(ChatFake):
    """Answers every plain call with the same text; the bound call always asks for search_documents."""

    def __init__(self, text):
        super().__init__()
        self.text = text

    def bound_reply(self, messages):
        query = question_of(messages)
        return tool_call_message([tool_call(SEARCH_TOOL_NAME, {"query": query}, "call-1")])

    def plain_reply(self, messages):
        return AIMessage(content=self.text)


class RecordingChat(ChatFake):
    """Pops one reply per plain call; directives script the bound call."""

    def __init__(self, replies):
        super().__init__()
        self.replies = list(replies)

    def bound_reply(self, messages):
        if self.replies and isinstance(self.replies[0], DIRECTIVES):
            directive = self.replies.pop(0)
            return self.run_directive(directive)
        query = question_of(messages)
        return tool_call_message([tool_call(SEARCH_TOOL_NAME, {"query": query}, "call-1")])

    def run_directive(self, directive):
        if isinstance(directive, BoundError):
            raise directive.error
        if isinstance(directive, DirectReply):
            return AIMessage(content=directive.text)
        if isinstance(directive, Search):
            return tool_call_message([tool_call(SEARCH_TOOL_NAME, {"query": directive.query}, "call-1")])
        return tool_call_message(directive.calls)

    def plain_reply(self, messages):
        if not self.replies:
            raise AssertionError("unexpected extra model call")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, DIRECTIVES):
            raise AssertionError(f"bound directive reached the plain chat: {reply!r}")
        return AIMessage(content=reply)


class FailingChat(ChatFake):
    """Raises the given error on the first model call (bound or plain)."""

    def __init__(self, error):
        super().__init__()
        self.error = error

    def bound_reply(self, messages):
        raise self.error

    def plain_reply(self, messages):
        raise self.error
