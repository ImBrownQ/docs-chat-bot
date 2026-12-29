"""Score one answer against a question with known evidence; plain string checks, no LLM judge."""
import posixpath
import re

from eval.question import DATA_DIRECTORY
from eval.text_match import contains_all, contains_evidence
from generation.citations import CITATION_PATTERN

OUT_OF_SCOPE = "out_of_scope"   # kind of a question the documents cannot answer: only "not found" is right
QUOTED = re.compile(r"'([^']+)'")       # the title and row key in a golden question: 'Ngày 3'


def evidence_share(text, evidence):
    """Share of evidence strings in the answer. Case is ignored: the model starts sentences with a capital."""
    if not evidence:
        return 0.0
    without_citations = CITATION_PATTERN.sub(" ", text)     # "[2]" is not the value 2
    folded_text = without_citations.casefold()
    found_count = 0
    for item in evidence:
        sentence_end_removed = item.rstrip(".")   # the model puts [n] before the period: "tuần 51 [1]."
        if contains_evidence(folded_text, sentence_end_removed.casefold()):
            found_count += 1
    return found_count / len(evidence)


def contains_all_ignoring_case(text, evidence):
    folded_evidence = [item.casefold() for item in evidence]
    return contains_all(text.casefold(), folded_evidence)


def cites_source(answer, store_source):
    for _number, chunk in answer.citations:
        if chunk.source == store_source:
            return True
    return False


def base_row(question, seconds):
    return {"id": question.id, "question": question.question, "kind": question.kind,
            "requires": question.requires, "seconds": seconds, "error": "", "answer": "",
            "cited": None, "not_found": None, "retrieved": None, "answer_evidence": None,
            "answer_correct": None, "judge_correct": None, "cited_right_source": None,
            "searched": None, "search_query": ""}


def without_echo(question_text, text):
    """Drops what the answer repeats from the question, so the 3 of "Mốc 'Ngày 3'" is not an answer value."""
    for quoted in QUOTED.findall(question_text):
        whole_term = rf"(?<!\w){re.escape(quoted)}(?!\w)"      # 'Tuần 1' must not eat the start of "Tuần 12"
        text = re.sub(whole_term, " ", text, flags=re.IGNORECASE)
    return text


def score_answer_text(row, question, text):
    """Sets the two answer scores; eval.rescore calls it again on an old report's answer text."""
    expected = question.answer_evidence or question.evidence     # the asked values, without column names
    share = evidence_share(without_echo(question.question, text), expected)
    row["answer_evidence"] = share
    row["answer_correct"] = share == 1.0


def measure(question, answer, seconds):
    row = base_row(question, seconds)
    row["answer"] = answer.text
    row["cited"] = None if answer.not_found else answer.cited      # "not found" has nothing to cite
    row["not_found"] = answer.not_found
    searched = bool(answer.chunks)
    row["searched"] = searched
    if searched:
        row["search_query"] = answer.rewritten_question or question.question
    if question.kind == OUT_OF_SCOPE:
        row["answer_correct"] = answer.not_found
        return row
    found_text = "\n".join(chunk.text for chunk in answer.chunks)
    row["retrieved"] = contains_all_ignoring_case(found_text, question.evidence)
    score_answer_text(row, question, answer.text)
    row["cited_right_source"] = cites_source(answer, posixpath.join(DATA_DIRECTORY, question.source))
    return row


def failed_row(question, error, seconds):
    row = base_row(question, seconds)
    row["error"] = error
    return row
