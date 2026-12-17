"""Score one answer against a question with known evidence; plain string checks, no LLM judge."""
import posixpath

from eval.question import DATA_DIRECTORY
from eval.text_match import contains_all, contains_evidence

OUT_OF_SCOPE = "out_of_scope"   # kind of a question the documents cannot answer: only "not found" is right


def evidence_share(text, evidence):
    """Share of evidence strings in the answer. Case is ignored: the model starts sentences with a capital."""
    if not evidence:
        return 0.0
    folded_text = text.casefold()
    found_count = 0
    for item in evidence:
        if contains_evidence(folded_text, item.casefold()):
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
            "answer_correct": None, "cited_right_source": None}


def measure(question, answer, seconds):
    row = base_row(question, seconds)
    row["answer"] = answer.text
    row["cited"] = None if answer.not_found else answer.cited      # "not found" has nothing to cite
    row["not_found"] = answer.not_found
    if question.kind == OUT_OF_SCOPE:
        row["answer_correct"] = answer.not_found
        return row
    found_text = "\n".join(chunk.text for chunk in answer.chunks)
    share = evidence_share(answer.text, question.evidence)
    row["retrieved"] = contains_all_ignoring_case(found_text, question.evidence)
    row["answer_evidence"] = share
    row["answer_correct"] = share == 1.0
    row["cited_right_source"] = cites_source(answer, posixpath.join(DATA_DIRECTORY, question.source))
    return row


def failed_row(question, error, seconds):
    row = base_row(question, seconds)
    row["error"] = error
    return row
