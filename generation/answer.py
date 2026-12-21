"""Answer a question from the indexed documents, with the chunks the answer cites."""
import re
from dataclasses import dataclass

from generation.citations import CITATION_PATTERN, cited_chunks
from generation.prompt import NOT_FOUND, build_messages
from ingestion.ollama import ollama_errors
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


def answer_question(question, retriever, chat):
    """retriever is any LangChain retriever whose documents come from chunk_to_document."""
    documents = retriever.invoke(question)
    chunks = tuple(document_to_chunk(document) for document in documents)
    with ollama_errors(chat.model):
        text = chat.invoke(build_messages(question, chunks)).content
    if says_not_found(text):
        # The model sometimes adds notes and [n] after the sentence; only the sentence is kept.
        return Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=chunks)
    citations = tuple(cited_chunks(text, chunks))
    return Answer(text=text, citations=citations, cited=bool(citations), not_found=False, chunks=chunks)
