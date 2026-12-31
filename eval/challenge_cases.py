"""Cases and loading for the multi-turn challenge eval."""
import json
from dataclasses import dataclass

from generation.history import HistoryTurn
from generation.routing import ACTION_LABELS

JUDGED_GROUPS = frozenset({"bot-sai", "user-sai", "van-lich-su"})


@dataclass(frozen=True)
class ChallengeCase:
    id: str
    group: str
    history: tuple[HistoryTurn, ...]
    message: str
    source: str
    must_contain: tuple[str, ...]
    must_not: tuple[str, ...]
    expect: str
    actions: frozenset[str]


def case_from_record(record):
    actions = frozenset(record["actions"])
    if not actions or not actions <= ACTION_LABELS:
        raise ValueError(f"Unknown actions in {record['id']}: {sorted(actions)}")
    history = tuple(HistoryTurn(turn["question"], turn["answer"]) for turn in record["history"])
    must_contain = record["must_contain"]
    if isinstance(must_contain, str):
        must_contain = [must_contain]
    return ChallengeCase(
        id=record["id"],
        group=record["group"],
        history=history,
        message=record["message"],
        source=record["source"],
        must_contain=tuple(must_contain),
        must_not=tuple(record.get("must_not", [])),
        expect=record["expect"],
        actions=actions,
    )


def load_cases(path):
    with open(path, encoding="utf-8") as file:
        records = json.load(file)
    return [case_from_record(record) for record in records]


def load_all(paths, limit=None):
    cases = []
    for path in paths:
        cases.extend(load_cases(path))
    if limit is not None:
        return cases[:limit]
    return cases
