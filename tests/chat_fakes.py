"""Shared fake-chat reply for the classifier call so existing scripted answer fakes stay unchanged."""
from langchain_core.messages import AIMessage

from generation.routing import ROUTE_SYSTEM_PROMPT

ASK_REPLY = "ASK"


def route_reply(messages, action=ASK_REPLY):
    """An AIMessage(action) when this is the classifier call; None for every other call."""
    if not messages:
        return None
    system_message = messages[0]
    if not isinstance(system_message, dict) or system_message.get("content") != ROUTE_SYSTEM_PROMPT:
        return None
    return AIMessage(content=action)
