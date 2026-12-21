"""CRAG search loop as a LangGraph graph: search, let the chat model grade the chunks, and when none helps,
rewrite the question once and search again.

Grading only decides whether to search again, never which chunks the answer sees: the 9B grader missed 6.8% of
the chunks holding the answer (Phase 7 probe), above the 5% the plan allowed for dropping chunks. For the same
reason the first search is kept after a rewrite: both searches are merged by rank."""
import functools
import logging
from typing import Any, TypedDict

import httpx
from langchain_core.exceptions import OutputParserException
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, ValidationError

from generation.prompt import numbered_chunk
from ingestion.ollama import OllamaError, ollama_errors
from retrieval.retriever import document_to_chunk, reciprocal_rank_fusion

logger = logging.getLogger(__name__)

MAX_REWRITES = 1
FORMAT_ERRORS = (OutputParserException, ValidationError)    # a reply the schema cannot read
GRADE_PROMPT = ("Câu hỏi: {question}\n\nCác đoạn tài liệu:\n{chunks}\n\n"
                "Liệt kê số thứ tự các đoạn có thông tin giúp trả lời câu hỏi. Không đoạn nào thì trả [].")
REWRITE_PROMPT = ("Câu hỏi sau không tìm được đoạn tài liệu phù hợp. Viết lại thành một câu hỏi tiếng Việt khác "
                  "để tìm tài liệu; giữ nguyên tên tài liệu trong ngoặc, mã số và con số; không thêm thông tin mới."
                  "\nCâu hỏi: {question}")


class Relevant(BaseModel):
    numbers: list[int] = Field(description="số thứ tự các đoạn giúp trả lời câu hỏi; [] nếu không đoạn nào")


class Rewritten(BaseModel):
    question: str


class SearchState(TypedDict):
    question: str           # as the user asked it: grading and answering always use this one
    search_question: str    # what is searched: the question, then its rewrite
    rankings: list          # the documents of every search, in order
    documents: list         # what the answer gets: the first search, or every chunk of every search merged by rank
    relevant: bool
    rewrites: int


def retrieve(state, retriever):
    rankings = state["rankings"] + [retriever.invoke(state["search_question"])]
    if len(rankings) == 1:
        return {"rankings": rankings, "documents": rankings[0]}
    every_chunk = sum(len(ranking) for ranking in rankings)     # merged by rank, none dropped
    return {"rankings": rankings, "documents": reciprocal_rank_fusion(rankings, every_chunk)}


def grade_prompt(question, documents):
    """The chunks as the answering model sees them (file, page, heading), so both judge the same text."""
    blocks = []
    for number, document in enumerate(documents, start=1):
        blocks.append(numbered_chunk(number, document_to_chunk(document)))
    return GRADE_PROMPT.format(question=question, chunks="\n\n".join(blocks))


def ask_structured(chat, schema, prompt):
    """The reply as schema, or None when grading or rewriting cannot help this question: an unreadable reply, a
    timeout, or an Ollama error the user cannot fix (a 500 from the runner). Errors with a fix (Ollama down, model missing) raise."""
    try:
        with ollama_errors(chat.model):
            return chat.with_structured_output(schema).invoke(prompt)
    except (*FORMAT_ERRORS, httpx.TimeoutException) as error:
        logger.warning("%s failed, falling back to the plain flow: %r", schema.__name__, error)
        return None
    except OllamaError as error:
        if error.hint:
            raise
        logger.warning("%s failed, falling back to the plain flow: %r", schema.__name__, error)
        return None


def grade(state, chat):
    documents = state["documents"]
    if not documents:
        return {"relevant": False}
    graded = ask_structured(chat, Relevant, grade_prompt(state["question"], documents))
    if graded is None:
        return {"relevant": True}       # no grade: answer as without grading
    in_list = [number for number in graded.numbers if 1 <= number <= len(documents)]
    return {"relevant": bool(in_list)}


def rewrite(state, chat):
    rewrites = state["rewrites"] + 1
    rewritten = ask_structured(chat, Rewritten, REWRITE_PROMPT.format(question=state["question"]))
    if rewritten is None or not rewritten.question.strip():
        return {"rewrites": rewrites}   # no rewrite: keep the first search
    return {"search_question": rewritten.question, "rewrites": rewrites}


def after_retrieve(state):
    """The last allowed search is answered as found: grading it could not change anything."""
    if state["rewrites"] >= MAX_REWRITES:
        return END
    return "grade"


def after_grade(state):
    if state["relevant"]:
        return END
    return "rewrite"


def after_rewrite(state):
    if state["search_question"] == state["question"]:
        return END              # nothing new to search
    return "retrieve"


def build_search_graph(retriever, chat: Any):
    graph = StateGraph(SearchState)
    graph.add_node("retrieve", functools.partial(retrieve, retriever=retriever))
    graph.add_node("grade", functools.partial(grade, chat=chat))
    graph.add_node("rewrite", functools.partial(rewrite, chat=chat))
    graph.add_edge(START, "retrieve")
    graph.add_conditional_edges("retrieve", after_retrieve, ["grade", END])
    graph.add_conditional_edges("grade", after_grade, ["rewrite", END])
    graph.add_conditional_edges("rewrite", after_rewrite, ["retrieve", END])
    return graph.compile()


def search_with_grading(question, retriever, chat):
    """The final state: documents to answer from, and whether the grader found a chunk of the first search relevant."""
    start = {"question": question, "search_question": question, "rankings": [], "documents": [],
             "relevant": False, "rewrites": 0}
    return build_search_graph(retriever, chat).invoke(start)
