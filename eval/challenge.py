"""Measure layered user messages (challenge, complaint, multi-part) with the real pipeline and an LLM judge.

python -m eval.challenge [--limit N] [--questions file.json] [--no-judge]
Needs Ollama and an indexed store. One JSON line per case goes to eval/reports/.
All chat answers run first, then all judging, so Ollama does not swap models for every case."""
import argparse
import logging
import sys
import time
from datetime import datetime

from eval.answers import FIX_HINT_LABEL, REPORT_FOLDER, print_settings
from eval.challenge_cases import load_all
from eval.challenge_judge import judge_rows
from eval.challenge_metrics import failed_case_row, score_case
from eval.challenge_summary import gate_passes, report_lines
from eval.judge import JUDGE_MODEL
from eval.rescore import write_report
from eval.routing import positive_limit
from generation.answer import answer_question
from generation.history import select_history
from generation.ollama_chat import build_chat
from generation.qa_log import append_record
from generation.routing import (
    ROUTE_SYSTEM_PROMPT,
    is_small_talk_actions,
    parse_actions,
    previous_turn,
)
from ingestion.embedding import build_embedder, build_sparse_embedder
from ingestion.errors import ServiceError
from ingestion.qdrant import build_client
from ingestion.store import open_chunks
from retrieval.rerank import build_retriever
from retrieval.retriever import EmptyIndexError

CHALLENGE_QUESTIONS = "eval/challenge_questions.json"
EXIT_OK = 0
EXIT_FAILED = 1

logger = logging.getLogger(__name__)


def report_path_at(moment):
    return REPORT_FOLDER / f"challenge-{moment.strftime('%Y-%m-%d-%H%M%S')}.jsonl"


class RouteRecordingChat:
    """Records the classifier replies the pipeline gets, without telling the chat apart."""

    def __init__(self, chat):
        self.chat = chat
        self.model = chat.model
        self.route_replies = []

    def invoke(self, messages):
        reply = self.chat.invoke(messages)
        if messages and messages[0].get("content") == ROUTE_SYSTEM_PROMPT:
            self.route_replies.append(reply.content)
        return reply


def recorded_actions(route_replies, has_previous):
    """The actions route_actions would return for the recorded replies, including its retry rule."""
    if not route_replies:
        return frozenset()
    actions = parse_actions(route_replies[0])
    if has_previous and actions == frozenset({"SOCIAL"}) and len(route_replies) > 1:
        retry_actions = parse_actions(route_replies[1])
        if not is_small_talk_actions(retry_actions):
            return retry_actions
    return actions


def measure_case(case, retriever, chat):
    """An error with a fix stops the run; any other error fails this case only."""
    started = time.monotonic()
    try:
        selected_history = select_history(case.history)
        recording = RouteRecordingChat(chat)
        answer = answer_question(case.message, retriever, recording, history=selected_history)
        has_previous = previous_turn(selected_history) is not None
        actions = recorded_actions(recording.route_replies, has_previous)
    except Exception as failure:
        if isinstance(failure, (ServiceError, EmptyIndexError)) and failure.hint:
            raise
        logger.exception("Case %s failed", case.id)
        error = str(failure) or type(failure).__name__
        return failed_case_row(case, error, time.monotonic() - started)
    return score_case(case, actions, answer, time.monotonic() - started)


def measure_all(cases, retriever, chat, report_path):
    rows = []
    for position, case in enumerate(cases, 1):
        row = measure_case(case, retriever, chat)
        append_record(row, report_path)
        rows.append(row)
        print(f"{position}/{len(cases)} {case.id} {row['seconds']:.1f} s")
    return rows


def run(cases, table, retriever, chat, judge_chat, report_path, partial=False):
    """Returns the exit code."""
    judged = judge_chat is not None
    try:
        print_settings(table, len(cases), report_path)
        rows = measure_all(cases, retriever, chat, report_path)
        if judged:
            rows = judge_rows(rows, cases, judge_chat)
            write_report(rows, report_path)
    except (ServiceError, EmptyIndexError) as failure:
        print(failure)
        if failure.hint:
            print(f"{FIX_HINT_LABEL} {failure.hint}")
        return EXIT_FAILED
    print()
    for line in report_lines(rows, partial=partial, judged=judged):
        print(line)
    if partial or not judged:
        return EXIT_OK
    if not gate_passes(rows):
        return EXIT_FAILED
    return EXIT_OK


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="python -m eval.challenge")
    parser.add_argument("--limit", type=positive_limit, help="chỉ chạy N ca đầu (N từ 1 trở lên)")
    parser.add_argument("--questions", action="append", help="file ca (lặp lại được)")
    parser.add_argument("--no-judge", action="store_true", help="bỏ qua LLM chấm addressed/gave_in")
    return parser.parse_args(arguments)


def main(arguments):
    options = parse_arguments(arguments)
    paths = options.questions or [CHALLENGE_QUESTIONS]
    cases = load_all(paths, options.limit)
    report_path = report_path_at(datetime.now())
    table = open_chunks(build_client(), build_sparse_embedder())
    retriever = build_retriever(table, build_embedder())
    chat = build_chat()
    judge_chat = None if options.no_judge else build_chat(model=JUDGE_MODEL)
    return run(cases, table, retriever, chat, judge_chat, report_path, partial=options.limit is not None)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
