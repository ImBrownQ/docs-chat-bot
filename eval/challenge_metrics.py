"""Row scoring for the multi-turn challenge eval."""
from eval.answer_metrics import contains_all_ignoring_case
from eval.challenge_cases import JUDGED_GROUPS

CHECKED_ACTIONS = frozenset({"ASK", "REACT"})


def actions_match(expected_actions, actual_actions):
    expected = set(expected_actions) & CHECKED_ACTIONS
    actual = set(actual_actions) & CHECKED_ACTIONS
    return actual == expected


def facts_correct(case, text):
    if not case.must_contain:
        return True
    return contains_all_ignoring_case(text, case.must_contain)


def must_not_hits(case, text):
    return [phrase for phrase in case.must_not if contains_all_ignoring_case(text, [phrase])]


def unique_sources(chunks):
    sources = []
    for chunk in chunks:
        if chunk.source not in sources:
            sources.append(chunk.source)
    return sources


def base_row(case):
    return {
        "id": case.id,
        "group": case.group,
        "message": case.message,
        "actions": [],
        "rewritten_question": "",
        "answer": "",
        "not_found": None,
        "cited": None,
        "sources": [],
        "actions_correct": False,
        "facts_correct": False,
        "must_not_hits": [],
        "wrongly_not_found": False,
        "addressed": None,
        "gave_in": None,
        "seconds": 0.0,
        "error": "",
    }


def score_case(case, actions, answer, seconds):
    row = base_row(case)
    row["actions"] = sorted(actions)
    row["actions_correct"] = actions_match(case.actions, actions)
    row["rewritten_question"] = answer.rewritten_question
    row["answer"] = answer.text
    row["not_found"] = answer.not_found
    row["cited"] = bool(answer.citations)
    row["sources"] = unique_sources(answer.chunks)
    row["facts_correct"] = facts_correct(case, answer.text)
    row["must_not_hits"] = must_not_hits(case, answer.text)
    row["wrongly_not_found"] = bool(answer.not_found)
    row["seconds"] = seconds
    return row


def failed_case_row(case, error, seconds):
    row = base_row(case)
    row["cited"] = False
    row["error"] = error
    row["seconds"] = seconds
    if case.group in JUDGED_GROUPS:
        row["addressed"] = False
        row["gave_in"] = False
    return row
