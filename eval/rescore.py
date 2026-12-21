"""Score an old eval.answers report again with the current scoring, without calling any model.

python -m eval.rescore eval/reports/answers-<time>.jsonl [--judge] [--questions file.json ...]
Writes answers-<time>-rescored.jsonl next to it. Retrieval stays as measured during the run.
--judge: an LLM also scores note/summary answers (column judge_correct, about 4 s per question)."""
import argparse
import json
import logging
import sys
from pathlib import Path

from eval.answer_metrics import OUT_OF_SCOPE, score_answer_text
from eval.answer_summary import judge_lines, summary_lines
from eval.answers import DEFAULT_QUESTION_FILES, FIX_HINT_LABEL
from eval.judge import JUDGE_MODEL, JUDGED_KINDS, judge_answer
from eval.question import load_questions
from generation.answer import says_not_found
from generation.ollama_chat import build_chat
from generation.prompt import NOT_FOUND
from ingestion.errors import ServiceError
from ingestion.ollama import ollama_errors

EXIT_OK = 0
EXIT_FAILED = 1

logger = logging.getLogger(__name__)


def read_report(path):
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def write_report(rows, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)       # eval/reports/ is gitignored: a fresh clone lacks it
    with open(path, "w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def questions_by_id(question_paths):
    questions = {}
    for path in question_paths:
        for question in load_questions(path):
            questions[question.id] = question
    return questions


def rescore_row(row, question):
    """Same rules as answer_question + measure: a "not found" answer keeps only that sentence."""
    new_row = dict(row)
    new_row["judge_correct"] = None
    if row["error"]:
        return new_row
    not_found = says_not_found(row["answer"])
    new_row["not_found"] = not_found
    if not_found:
        new_row["answer"] = NOT_FOUND
        new_row["cited"] = None
    if question.kind == OUT_OF_SCOPE:
        new_row["answer_correct"] = not_found
        return new_row
    if not_found:
        new_row["cited_right_source"] = False
        score_answer_text(new_row, question, NOT_FOUND)
        return new_row
    score_answer_text(new_row, question, row["answer"])
    return new_row


def rescore_rows(rows, questions):
    """A row whose question is gone raises KeyError: the report and the question files do not match."""
    return [rescore_row(row, questions[row["id"]]) for row in rows]


def judge_row(row, question, chat):
    new_row = dict(row, judge_correct=None)
    if row["error"] or question.kind not in JUDGED_KINDS:
        return new_row
    if row["not_found"]:
        new_row["judge_correct"] = False
        return new_row
    try:
        with ollama_errors(chat.model):
            new_row["judge_correct"] = judge_answer(chat, question, row["answer"])
    except ServiceError as failure:
        if failure.hint:            # Ollama down or model missing: every question would fail
            raise
        logger.exception("Judging %s failed", row["id"])
    except Exception:               # bad JSON, a timeout: this question stays unjudged (None)
        logger.exception("Judging %s failed", row["id"])
    return new_row


def judge_rows(rows, questions, chat):
    judged = []
    for position, row in enumerate(rows, 1):
        judged.append(judge_row(row, questions[row["id"]], chat))
        print(f"\rLLM chấm {position}/{len(rows)}", end="", flush=True)
    print()
    return judged


def rescored_path(report_path):
    report_path = Path(report_path)
    return report_path.with_name(f"{report_path.stem}-rescored.jsonl")


def run(report_path, question_paths, judge_chat=None):
    """Returns the exit code."""
    questions = questions_by_id(question_paths)
    report_rows = read_report(report_path)
    missing = [row["id"] for row in report_rows if row["id"] not in questions]
    if missing:
        print(f"Không có trong file câu hỏi: {', '.join(missing)}")
        print(f"{FIX_HINT_LABEL} thêm --questions <file> như lúc chạy eval.answers")
        return EXIT_FAILED
    rows = rescore_rows(report_rows, questions)
    output_path = rescored_path(report_path)
    write_report(rows, output_path)             # saved first: judging takes minutes and may stop
    if judge_chat is not None:
        try:
            rows = judge_rows(rows, questions, judge_chat)
        except ServiceError as failure:
            print(failure)
            print(f"{FIX_HINT_LABEL} {failure.hint}")
            return EXIT_FAILED
        write_report(rows, output_path)
    print(f"Đã chấm lại: {output_path}")
    for line in summary_lines(rows):
        print(line)
    if judge_chat is not None:
        print()
        for line in judge_lines(rows, judge_chat.model):
            print(line)
    return EXIT_OK


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="python -m eval.rescore")
    parser.add_argument("report", help="file answers-*.jsonl của eval.answers")
    parser.add_argument("--judge", action="store_true", help=f"LLM chấm câu note/summary ({JUDGE_MODEL})")
    parser.add_argument("--questions", action="append", help="file câu hỏi như lúc chạy eval.answers (lặp lại được)")
    return parser.parse_args(arguments)


def main(arguments):
    options = parse_arguments(arguments)
    judge_chat = build_chat(model=JUDGE_MODEL) if options.judge else None
    question_paths = options.questions or list(DEFAULT_QUESTION_FILES)
    return run(options.report, question_paths, judge_chat)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
