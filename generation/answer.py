"""Answer a question from the indexed documents, with the chunks the answer cites."""
from dataclasses import dataclass

from generation.citations import cited_chunks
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


def answer_question(question, retriever, chat):
    """retriever is any LangChain retriever whose documents come from chunk_to_document."""
    documents = retriever.invoke(question)
    chunks = tuple(document_to_chunk(document) for document in documents)
    with ollama_errors(chat.model):
        text = chat.invoke(build_messages(question, chunks)).content
    if NOT_FOUND in text:
        # The model sometimes adds notes and [n] after the sentence; only the sentence is kept.
        return Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=chunks)
    citations = tuple(cited_chunks(text, chunks))
    return Answer(text=text, citations=citations, cited=bool(citations), not_found=False, chunks=chunks)
