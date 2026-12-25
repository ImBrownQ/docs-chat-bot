"""Bounded recent conversation turns used by follow-up rewriting and the answer prompt."""
from dataclasses import dataclass

MAX_HISTORY_TURNS = 5
MAX_HISTORY_CHARS = 4000
ELLIPSIS = "…"


@dataclass(frozen=True)
class HistoryTurn:
    question: str
    answer: str


def history_chars(turns):
    return sum(len(turn.question) + len(turn.answer) for turn in turns)


def clip_turn(turn, budget):
    if budget <= 0:
        return HistoryTurn("", "")
    if len(turn.question) >= budget:
        return HistoryTurn(turn.question[:budget], "")
    remaining = budget - len(turn.question)
    if len(turn.answer) <= remaining:
        return turn
    if remaining == 1:
        return HistoryTurn(turn.question, ELLIPSIS)
    clipped = turn.answer[:remaining - 1].rstrip() + ELLIPSIS
    return HistoryTurn(turn.question, clipped)


def select_history(turns, max_turns=MAX_HISTORY_TURNS, max_chars=MAX_HISTORY_CHARS):
    """The most recent answer-bearing turns that fit the turn and character limits, oldest first."""
    if max_turns <= 0 or max_chars <= 0:
        return ()
    selected = []
    remaining = max_chars
    for turn in reversed(tuple(turns)):
        if len(selected) >= max_turns:
            break
        size = len(turn.question) + len(turn.answer)
        if size <= remaining:
            selected.append(turn)
            remaining -= size
            continue
        if not selected:
            selected.append(clip_turn(turn, remaining))
        break
    return tuple(reversed(selected))


def turns_from_exchanges(exchanges):
    """Turns for exchanges with an answer; errors and notices have no answer and are dropped."""
    turns = []
    for exchange in exchanges:
        answer = getattr(exchange, "answer", None)
        if answer is None:
            continue
        text = answer if isinstance(answer, str) else getattr(answer, "text", "")
        if not isinstance(text, str):
            text = str(text)
        turns.append(HistoryTurn(question=getattr(exchange, "question", ""), answer=text))
    return tuple(turns)
