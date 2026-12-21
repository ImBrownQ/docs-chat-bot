"""Answer a question from the indexed documents, with the chunks the answer cites."""
import re
from dataclasses import dataclass

from generation.citations import CITATION_PATTERN, cited_chunks
from generation.graph import search_with_grading
from generation.prompt import NOT_FOUND, build_messages
from ingestion.errors import ServiceError
from ingestion.ollama import ollama_errors
from ingestion.settings import ANSWER_MODE, GRAPH_MODE, SIMPLE_MODE
from retrieval.retriever import document_to_chunk


@dataclass(frozen=True)
class Answer:
    text: str
    citations: tuple    # (n, Chunk) pairs, n as the model wrote it
    cited: bool         # has a valid citation, or says not found; False means warn the user
    not_found: bool
    chunks: tuple       # every chunk the search found, cited or not, best first


NOT_FOUND_SENTENCE = NOT_FOUND.rstrip(".").casefold()
SENTENCE_END = (".", "!", "\n")
ENDED_SENTENCE = re.compile(r"[.!?](\s|$)")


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


def answer_question(question, retriever, chat, mode=None):
    """retriever is any LangChain retriever whose documents come from chunk_to_document.
    The graph mode also searches a rewritten question when the chat model finds no chunk of the first search relevant."""
    mode = mode or ANSWER_MODE          # read at call time, so tests can pin it
    if mode == SIMPLE_MODE:
        return answer_from_documents(question, retriever.invoke(question), chat)
    if mode != GRAPH_MODE:
        raise ServiceError(f"ANSWER_MODE không hợp lệ: {mode!r}.", hint=f"ANSWER_MODE={SIMPLE_MODE} hoặc ANSWER_MODE={GRAPH_MODE}")
    # The answering model decides "not found" from the chunks, as in simple mode: the grader misses some answers.
    state = search_with_grading(question, retriever, chat)
    return answer_from_documents(question, state["documents"], chat)


def answer_from_documents(question, documents, chat):
    chunks = tuple(document_to_chunk(document) for document in documents)
    with ollama_errors(chat.model):
        text = chat.invoke(build_messages(question, chunks)).content
    if says_not_found(text):
        # The model sometimes adds notes and [n] after the sentence; only the sentence is kept.
        return Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=chunks)
    citations = tuple(cited_chunks(text, chunks))
    return Answer(text=text, citations=citations, cited=bool(citations), not_found=False, chunks=chunks)
