"""Answer a question from the indexed documents, with the chunks the answer cites."""
import re
from dataclasses import dataclass

from generation.citations import CITATION_PATTERN, cited_chunks, cited_numbers
from generation.evidence import in_table_order
from generation.history import select_history
from generation.prompt import NOT_FOUND, build_messages
from generation.rewrite import repeats_old_question, rewrite_question
from generation.routing import (
    is_challenge_actions,
    is_small_talk_actions,
    route_actions,
    small_talk_reply,
)
from ingestion.ollama import ollama_errors
from retrieval.retriever import document_to_chunk


@dataclass(frozen=True)
class Answer:
    text: str
    citations: tuple    # (n, Chunk) pairs, n as the model wrote it
    cited: bool         # has a valid citation, or says not found; False means warn the user
    not_found: bool
    chunks: tuple       # every chunk kept after re-ranking, cited or not (parts of one table in table order)
    rewritten_question: str = ""

    @property
    def is_small_talk(self):
        """No retrieved chunks and not the not-found answer: the reply came without a search."""
        return not self.chunks and not self.not_found


NOT_FOUND_SENTENCE = NOT_FOUND.rstrip(".").casefold()
# Heuristic: a pointer to a source is shorter than an answer.
MIN_ANSWER_WORDS = 5
SENTENCE_END = (".", "!", "\n")
ENDED_SENTENCE = re.compile(r"[.!?](\s|$)")


def not_found_parts(text):
    """The folded text before and after the NOT_FOUND sentence; None when the sentence is absent."""
    folded = text.casefold()
    start = folded.find(NOT_FOUND_SENTENCE)
    if start < 0:
        return None
    end = start + len(NOT_FOUND_SENTENCE)
    return folded[:start], folded[end:]


def says_not_found(text):
    """The reply holds NOT_FOUND as a whole sentence, any case, maybe after a lead-in ("Dựa trên tài liệu, …").
    When unsure, it is an answer: a lead-in with an [n] or a finished sentence may hold one part of the answer,
    and the sentence must end there ("…, nhưng theo đoạn [2]…" goes on)."""
    parts = not_found_parts(text)
    if parts is None:
        return False
    lead_in, after = parts
    if CITATION_PATTERN.search(lead_in) or ENDED_SENTENCE.search(lead_in):
        return False
    rest = CITATION_PATTERN.sub("", after).lstrip(" ")         # "… trong tài liệu [1]." still ends there
    return rest.strip() == "" or rest.startswith(SENTENCE_END)


def answers_after_not_found(text, citations):
    """A challenge reply may mention the earlier not-found sentence and then answer:
    there is a lead-in before it, and at least MIN_ANSWER_WORDS words with a valid [n] after it.
    A reply that opens with the not-found sentence has no lead-in and is reduced as in a normal turn."""
    parts = not_found_parts(text)
    if parts is None:
        return False
    lead_in, after = parts
    if not lead_in.strip():
        return False
    if not set(cited_numbers(after)) & {number for number, _chunk in citations}:
        return False
    without_citations = CITATION_PATTERN.sub("", after)
    return len(re.findall(r"\w+", without_citations)) >= MIN_ANSWER_WORDS


def answer_question(question, retriever, chat, history=()):
    """retriever is any LangChain retriever whose documents come from chunk_to_document."""
    selected_history = select_history(history)
    actions = route_actions(question, chat, selected_history)
    if is_small_talk_actions(actions):
        reply = small_talk_reply(question, chat, selected_history, actions)
        return Answer(text=reply, citations=(), cited=True, not_found=False, chunks=())
    is_challenge = bool(selected_history) and is_challenge_actions(actions)
    rewritten = ""
    if selected_history:
        rewritten = rewrite_question(question, selected_history, chat, is_challenge=is_challenge)
    query = rewritten or question
    repeated_question = rewritten if repeats_old_question(rewritten, selected_history) else ""
    documents = retriever.invoke(query)
    found_chunks = tuple(document_to_chunk(document) for document in documents)
    chunks = in_table_order(found_chunks)       # the numbers [n] follow this order
    with ollama_errors(chat.model):
        messages = build_messages(
            question, chunks, selected_history, search_query=query, is_challenge=is_challenge,
            repeated_question=repeated_question)
        text = chat.invoke(messages).content
    citations = tuple(cited_chunks(text, chunks))
    if says_not_found(text) and not (is_challenge and answers_after_not_found(text, citations)):
        # The model sometimes adds notes and [n] after the sentence; only the sentence is kept.
        return Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=chunks,
                      rewritten_question=rewritten)
    return Answer(text=text, citations=citations, cited=bool(citations), not_found=False, chunks=chunks,
                  rewritten_question=rewritten)
