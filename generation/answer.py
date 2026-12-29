"""Answer a question from the indexed documents, with the chunks the answer cites."""
import re
from dataclasses import dataclass

from langchain_core.messages import AIMessage, ToolMessage

from generation.citations import CITATION_PATTERN, cited_chunks
from generation.document_search import SEARCH_TOOL, SEARCH_TOOL_NAME, run_tool_calls
from generation.history import select_history
from generation.prompt import NOT_FOUND, build_messages, build_tool_result
from ingestion.ollama import ollama_errors


@dataclass(frozen=True)
class Answer:
    text: str
    citations: tuple    # (n, Chunk) pairs, n as the model wrote it
    cited: bool         # has a valid citation, or says not found; False means warn the user
    not_found: bool
    chunks: tuple       # every chunk the search found, cited or not, best first
    rewritten_question: str = ""


NOT_FOUND_SENTENCE = NOT_FOUND.rstrip(".").casefold()
SENTENCE_END = (".", "!", "\n")
ENDED_SENTENCE = re.compile(r"[.!?](\s|$)")
DIRECT_REPLY_NOTE = "Trả lời trực tiếp, không tra cứu tài liệu."
FORCED_CALL_ID = "forced-search"
REPEATED_RESULT_NOTE = "Kết quả tìm kiếm giống như kết quả ở lời gọi công cụ trước."


def says_not_found(text):
    """The reply holds NOT_FOUND as a whole sentence, any case, maybe after a lead-in ("Dựa trên tài liệu, …").
    When unsure, it is an answer: a lead-in with an [n] or a finished sentence may hold one part of the answer,
    and the sentence must end there ("…, nhưng theo đoạn [2]…" goes on)."""
    folded = text.casefold()
    start = folded.find(NOT_FOUND_SENTENCE)
    if start < 0:
        return False
    lead_in = folded[:start]
    if CITATION_PATTERN.search(lead_in) or ENDED_SENTENCE.search(lead_in):
        return False
    after = folded[start + len(NOT_FOUND_SENTENCE):]
    rest = CITATION_PATTERN.sub("", after).lstrip(" ")         # "… trong tài liệu [1]." still ends there
    return rest.strip() == "" or rest.startswith(SENTENCE_END)


def forced_tool_call(question):
    return {"name": SEARCH_TOOL_NAME, "args": {"query": question}, "id": FORCED_CALL_ID}


def tool_result_messages(tool_calls, full_result):
    messages = []
    for index, tool_call in enumerate(tool_calls):
        content = full_result if index == 0 else REPEATED_RESULT_NOTE
        messages.append(ToolMessage(content=content, tool_call_id=tool_call["id"], name=tool_call["name"]))
    return messages


def rewritten_question(question, queries):
    search_label = " | ".join(queries)
    if search_label == question:
        return ""
    return search_label


def answered(text, chunks, rewritten):
    if says_not_found(text):
        # The model sometimes adds notes and [n] after the sentence; only the sentence is kept.
        return Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=chunks,
                      rewritten_question=rewritten)
    citations = tuple(cited_chunks(text, chunks))
    return Answer(text=text, citations=citations, cited=bool(citations), not_found=False, chunks=chunks,
                  rewritten_question=rewritten)


def answer_question(question, retriever, chat, history=()):
    """retriever is any LangChain retriever whose documents come from chunk_to_document."""
    selected_history = select_history(history)
    messages = build_messages(question, selected_history)
    with ollama_errors(chat.model):
        first = chat.bind_tools([SEARCH_TOOL]).invoke(messages)
    text = first.content
    tool_calls = list(first.tool_calls or [])
    if not tool_calls:
        direct_reply = (
            isinstance(text, str)
            and text.strip()
            and NOT_FOUND_SENTENCE not in text.casefold()
        )
        if direct_reply:
            return Answer(text=text.strip(), citations=(), cited=False, not_found=False, chunks=())
        tool_calls = [forced_tool_call(question)]
        first = AIMessage(content="", tool_calls=tool_calls)
    chunks, queries = run_tool_calls(tool_calls, question, retriever)
    full_result = build_tool_result(question, chunks, selected_history)
    conversation = list(messages)
    conversation.append(first)
    conversation.extend(tool_result_messages(tool_calls, full_result))
    with ollama_errors(chat.model):
        reply = chat.invoke(conversation)
    return answered(reply.content, chunks, rewritten_question(question, queries))
