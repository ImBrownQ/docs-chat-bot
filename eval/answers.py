"""Measure answer quality with the real pipeline (search → LLM) on questions with known evidence.

python -m eval.answers [--limit N] [--questions file.json ...]
Needs Ollama and an indexed store. One JSON line per question goes to eval/reports/."""
import argparse
import logging
import sys
import time
from datetime import datetime

from eval.answer_metrics import failed_row, measure
from eval.answer_summary import summary_lines
from eval.question import GOLDEN_QUESTIONS, SAMPLE_QUESTIONS, load_questions
from generation.answer import answer_question
from generation.ollama_chat import build_chat
from generation.qa_log import append_record
from ingestion.embedding import build_embedder, build_sparse_embedder
from ingestion.errors import ServiceError
from ingestion.qdrant import build_client
from ingestion.settings import ANSWER_MODE, CHAT_MODEL, EMBED_MODEL, PROJECT_ROOT, RERANK_MODEL
from ingestion.store import count_rows, open_chunks
from retrieval.rerank import build_retriever
from retrieval.retriever import TOP_K, EmptyIndexError

OUT_OF_SCOPE_QUESTIONS = "eval/out_of_scope_questions.json"
DEFAULT_QUESTION_FILES = (GOLDEN_QUESTIONS, SAMPLE_QUESTIONS, OUT_OF_SCOPE_QUESTIONS)
REPORT_FOLDER = PROJECT_ROOT / "eval" / "reports"
EXIT_OK = 0
EXIT_FAILED = 1
FIX_HINT_LABEL = "Cách sửa:"
MARKS = {True: "✓", False: "✗", None: "!"}

logger = logging.getLogger(__name__)


def answer_one(question, retriever, chat):
    """An error with a fix (Ollama down, missing model, empty store) would fail every question: it stops
    the run. Anything else (a timeout, an Ollama 500) fails this question only."""
    started = time.monotonic()
    try:
        answer = answer_question(question.question, retriever, chat)
    except (ServiceError, EmptyIndexError) as failure:
        if failure.hint:
            raise
        logger.exception("Question %s failed", question.id)
        return failed_row(question, str(failure), time.monotonic() - started)
    except Exception as failure:
        logger.exception("Question %s failed", question.id)
        return failed_row(question, str(failure) or type(failure).__name__, time.monotonic() - started)
    return measure(question, answer, time.monotonic() - started)


def answer_all(questions, retriever, chat, report_path):
    rows = []
    for position, question in enumerate(questions, 1):
        row = answer_one(question, retriever, chat)
        append_record(row, report_path)
        rows.append(row)
        mark = MARKS[row["answer_correct"]]
        print(f"{position}/{len(questions)} {question.id} {mark} {row['seconds']:.1f} s")
    return rows


def load_all(question_paths, limit):
    questions = []
    for path in question_paths:
        questions.extend(load_questions(path))
    if limit is not None:
        return questions[:limit]
    return questions


def print_settings(table, question_count, report_path):
    print(f"Model: {CHAT_MODEL}, embed: {EMBED_MODEL}, rerank: {RERANK_MODEL or 'tắt'}, top_k: {TOP_K}, "
          f"answer mode: {ANSWER_MODE}, "
          f"chunk trong kho: {count_rows(table)}, câu hỏi: {question_count}")
    print(f"Kết quả từng câu: {report_path}")


def run(question_paths, limit, table, retriever, chat, report_path):
    """Returns the exit code."""
    questions = load_all(question_paths, limit)
    try:
        print_settings(table, len(questions), report_path)      # counts the chunks: Qdrant may be down
        rows = answer_all(questions, retriever, chat, report_path)
    except (ServiceError, EmptyIndexError) as failure:
        print(failure)
        if failure.hint:
            print(f"{FIX_HINT_LABEL} {failure.hint}")
        return EXIT_FAILED
    print()
    for line in summary_lines(rows):
        print(line)
    return EXIT_OK


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="python -m eval.answers")
    parser.add_argument("--limit", type=int, help="chỉ chạy N câu đầu")
    parser.add_argument("--questions", action="append", help="file câu hỏi (lặp lại được)")
    return parser.parse_args(arguments)


def report_path_at(moment):
    """Seconds in the name: two runs a minute apart must not append to one file."""
    return REPORT_FOLDER / f"answers-{moment.strftime('%Y-%m-%d-%H%M%S')}.jsonl"


def main(arguments):
    options = parse_arguments(arguments)
    question_paths = options.questions or list(DEFAULT_QUESTION_FILES)
    report_path = report_path_at(datetime.now())
    table = open_chunks(build_client(), build_sparse_embedder())
    retriever = build_retriever(table, build_embedder())
    return run(question_paths, options.limit, table, retriever, build_chat(), report_path)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
