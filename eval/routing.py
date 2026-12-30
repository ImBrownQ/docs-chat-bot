"""Measure the small-talk classifier on hand-written routing questions and the eval question sets.

python -m eval.routing [--limit N]
Needs Ollama (chat model). One call at a time, because there is a single local Ollama."""
import argparse
import json
import logging
import statistics
import sys
import time
from dataclasses import dataclass

from eval.answers import FIX_HINT_LABEL, OUT_OF_SCOPE_QUESTIONS
from eval.question import GOLDEN_QUESTIONS, SAMPLE_QUESTIONS, load_questions
from eval.summary import table_header, table_row
from generation.history import HistoryTurn
from generation.ollama_chat import build_chat
from generation.routing import SMALL_TALK_LABEL, is_small_talk_actions, route_actions
from ingestion.errors import ServiceError

ROUTING_QUESTIONS = "eval/routing_questions.json"
CONTRACT_QUESTIONS = "eval/contract_questions.json"
EVAL_QUESTION_FILES = (GOLDEN_QUESTIONS, SAMPLE_QUESTIONS, CONTRACT_QUESTIONS, OUT_OF_SCOPE_QUESTIONS)
SEARCH_LABEL = "SEARCH"
EVAL_GROUP = "eval"
OUT_OF_SCOPE_GROUP = "ngoài phạm vi"
EVAL_PREVIOUS = HistoryTurn(
    question="làm sao để được làm việc từ xa ?",
    answer="Nhân viên phải hoàn thành thử việc, có thiết bị đáp ứng yêu cầu bảo mật [2]. "
           "Quản lý trực tiếp phê duyệt trong năm ngày làm việc [3].",
)
CHAT_GATE_RATE = 0.93
PARTIAL_GATE_MESSAGE = "Ngưỡng: không đánh giá (chạy một phần do --limit)"
EXIT_OK = 0
EXIT_FAILED = 1

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RoutingQuestion:
    question: str
    label: str
    group: str
    previous: HistoryTurn | None = None


def previous_from_record(record):
    previous = record.get("previous")
    if not previous:
        return None
    return HistoryTurn(question=previous["question"], answer=previous["answer"])


def load_routing_questions(path=ROUTING_QUESTIONS):
    with open(path, encoding="utf-8") as file:
        records = json.load(file)
    return [
        RoutingQuestion(question=record["question"], label=record["label"], group=record["group"],
                        previous=previous_from_record(record))
        for record in records
    ]


def load_eval_questions(paths=EVAL_QUESTION_FILES):
    routing_questions = []
    for path in paths:
        group = OUT_OF_SCOPE_GROUP if path == OUT_OF_SCOPE_QUESTIONS else EVAL_GROUP
        for question in load_questions(path):
            routing_questions.append(RoutingQuestion(question=question.question, label=SEARCH_LABEL, group=group,
                                                     previous=EVAL_PREVIOUS))
    return routing_questions


def load_all(routing_path=ROUTING_QUESTIONS, eval_paths=EVAL_QUESTION_FILES, limit=None):
    questions = load_routing_questions(routing_path)
    questions.extend(load_eval_questions(eval_paths))
    if limit is not None:
        return questions[:limit]
    return questions


def item_history(item):
    if item.previous is None:
        return ()
    return (item.previous,)


def classify(item, chat):
    actions = route_actions(item.question, chat, item_history(item))
    if is_small_talk_actions(actions):
        return SMALL_TALK_LABEL
    return SEARCH_LABEL


def failed_row(item, error, seconds):
    return {"group": item.group, "question": item.question, "expected": item.label,
            "predicted": "LỖI", "correct": False, "seconds": seconds, "error": error}


def measure_question(item, chat):
    """An error with a hint stops the run; any other error fails this question only."""
    started = time.monotonic()
    try:
        predicted = classify(item, chat)
    except ServiceError as failure:
        if failure.hint:
            raise
        logger.exception("Question %r failed", item.question)
        return failed_row(item, str(failure), time.monotonic() - started)
    except Exception as failure:
        logger.exception("Question %r failed", item.question)
        error = str(failure) or type(failure).__name__
        return failed_row(item, error, time.monotonic() - started)
    seconds = time.monotonic() - started
    return {"group": item.group, "question": item.question, "expected": item.label,
            "predicted": predicted, "correct": predicted == item.label, "seconds": seconds, "error": ""}


def measure_all(questions, chat):
    rows = []
    for item in questions:
        rows.append(measure_question(item, chat))
    return rows


def group_names(rows):
    names = []
    for row in rows:
        if row["group"] not in names:
            names.append(row["group"])
    return names


def group_lines(rows):
    lines = table_header(["nhóm", "đúng"])
    for group in group_names(rows):
        members = [row for row in rows if row["group"] == group]
        correct = [row for row in members if row["correct"]]
        lines.append(table_row([group, f"{len(correct)}/{len(members)}"]))
    return lines


def gate_parts(rows):
    gated = [row for row in rows if row["group"] != OUT_OF_SCOPE_GROUP]
    search_rows = [row for row in gated if row["expected"] == SEARCH_LABEL]
    chat_rows = [row for row in gated if row["expected"] == SMALL_TALK_LABEL]
    search_correct = [row for row in search_rows if row["correct"]]
    chat_correct = [row for row in chat_rows if row["correct"]]
    return search_correct, search_rows, chat_correct, chat_rows


def gate_passes(rows):
    search_correct, search_rows, chat_correct, chat_rows = gate_parts(rows)
    if len(search_correct) < len(search_rows):
        return False
    if not chat_rows:
        return True
    return len(chat_correct) / len(chat_rows) >= CHAT_GATE_RATE


def gate_lines(rows):
    search_correct, search_rows, chat_correct, chat_rows = gate_parts(rows)
    chat_rate = len(chat_correct) / len(chat_rows) if chat_rows else 1.0
    status = "ĐẠT" if gate_passes(rows) else "KHÔNG ĐẠT"
    return [f"Ngưỡng: {status} (SEARCH {len(search_correct)}/{len(search_rows)}, "
            f"CHAT {len(chat_correct)}/{len(chat_rows)} = {chat_rate:.1%})"]


def wrong_lines(rows):
    wrong = [row for row in rows if not row["correct"]]
    if not wrong:
        return ["Không có câu sai."]
    lines = [f"Câu sai ({len(wrong)}):"]
    for row in wrong:
        error = row.get("error", "")
        if error:
            lines.append(f"- [{row['group']}] {row['question']} → lỗi: {error} (mong đợi {row['expected']})")
        else:
            lines.append(f"- [{row['group']}] {row['question']} → {row['predicted']} (mong đợi {row['expected']})")
    return lines


def median_seconds(rows):
    return statistics.median(row["seconds"] for row in rows)


def report_lines(rows, partial=False):
    correct = [row for row in rows if row["correct"]]
    lines = group_lines(rows)
    lines.append("")
    lines.append(f"Tổng: {len(correct)}/{len(rows)} câu đúng")
    lines.append(f"Trung vị mỗi lần gọi: {median_seconds(rows):.2f} s")
    lines.append("")
    if partial:
        lines.append(PARTIAL_GATE_MESSAGE)
    else:
        lines.extend(gate_lines(rows))
    lines.append("")
    lines.extend(wrong_lines(rows))
    return lines


def run(questions, chat, partial=False):
    rows = measure_all(questions, chat)
    for line in report_lines(rows, partial=partial):
        print(line)
    return rows


def positive_limit(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("phải là số nguyên từ 1 trở lên") from error
    if number < 1:
        raise argparse.ArgumentTypeError("phải từ 1 trở lên")
    return number


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="python -m eval.routing")
    parser.add_argument("--limit", type=positive_limit, help="chỉ chạy N câu đầu (N từ 1 trở lên)")
    return parser.parse_args(arguments)


def main(arguments):
    options = parse_arguments(arguments)
    questions = load_all(limit=options.limit)
    partial = options.limit is not None
    try:
        rows = run(questions, build_chat(), partial=partial)
    except ServiceError as failure:
        print(failure)
        if failure.hint:
            print(f"{FIX_HINT_LABEL} {failure.hint}")
        return EXIT_FAILED
    if not partial and not gate_passes(rows):
        return EXIT_FAILED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
