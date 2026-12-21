"""Measure retrieval only (evidence in the top chunks), without the chat model: a few minutes instead of 20.

python -m eval.retrieval [--compare eval/reports/retrieval-<time>.jsonl] [--limit N]
Needs Ollama (embeddings) and an indexed store. One JSON line per question goes to eval/reports/.
Questions without evidence (out of scope, the chart question) are left out, so the count is 220, not 221."""
import argparse
import logging
import sys
from datetime import datetime

from eval.answer_metrics import contains_all_ignoring_case
from eval.answer_summary import rate_cell
from eval.answers import DEFAULT_QUESTION_FILES, FIX_HINT_LABEL, REPORT_FOLDER, load_all
from eval.rescore import read_report
from eval.summary import table_header, table_row
from generation.qa_log import append_record
from ingestion.embedding import build_embedder, build_sparse_embedder
from ingestion.errors import ServiceError
from ingestion.qdrant import build_client
from ingestion.store import open_chunks
from retrieval.rerank import build_retriever
from retrieval.retriever import EmptyIndexError, document_to_chunk

EXIT_OK = 0
EXIT_FAILED = 1
ALL_QUESTIONS = "tất cả"

logger = logging.getLogger(__name__)


def search_row(question, retriever):
    chunks = [document_to_chunk(document) for document in retriever.invoke(question.question)]
    found_text = "\n".join(chunk.text for chunk in chunks)
    return {"id": question.id, "kind": question.kind, "requires": question.requires, "error": "",
            "retrieved": contains_all_ignoring_case(found_text, question.evidence),
            "chunk_ids": [chunk.chunk_id for chunk in chunks]}


def measure_one(question, retriever):
    """Like eval.answers.answer_one: an error with a fix stops the run, any other fails this question only."""
    try:
        return search_row(question, retriever)
    except (ServiceError, EmptyIndexError) as failure:
        if failure.hint:
            raise
        error = str(failure)
    except Exception as failure:
        error = str(failure) or type(failure).__name__
    logger.exception("Question %s failed", question.id)
    return {"id": question.id, "kind": question.kind, "requires": question.requires, "error": error,
            "retrieved": None, "chunk_ids": []}


def measure_all(questions, retriever, report_path):
    """Each row is written as soon as it is measured: a stopped run keeps what it found."""
    with_evidence = [question for question in questions if question.evidence]
    rows = []
    for position, question in enumerate(with_evidence, 1):
        row = measure_one(question, retriever)
        append_record(row, report_path)
        rows.append(row)
        print(f"\rTìm {position}/{len(with_evidence)}", end="", flush=True)
    print()
    return rows


def group_lines(rows, field):
    lines = table_header([field, "câu", "tìm ra"])
    for group in sorted({row[field] for row in rows}):
        members = [row for row in rows if row[field] == group]
        lines.append(table_row([group, len(members), rate_cell(members, "retrieved")]))
    return lines


def retrieval_lines(rows):
    lines = table_header(["", "câu", "tìm ra"])
    lines.append(table_row([ALL_QUESTIONS, len(rows), rate_cell(rows, "retrieved")]))
    lines.append("")
    lines.extend(group_lines(rows, "requires"))
    lines.append("")
    lines.extend(group_lines(rows, "kind"))
    return lines


def compare_lines(before_rows, after_rows):
    """Questions found now but not before (gained) and the reverse (lost); both sides must have the question."""
    before = {row["id"]: row for row in before_rows}
    shared = [row for row in after_rows if row["id"] in before]
    gained = [row["id"] for row in shared if row["retrieved"] is True and before[row["id"]]["retrieved"] is False]
    lost = [row["id"] for row in shared if row["retrieved"] is False and before[row["id"]]["retrieved"] is True]
    changed = [row for row in shared if row["chunk_ids"] != before[row["id"]]["chunk_ids"]]
    return [f"Thêm ({len(gained)}): {', '.join(gained)}",
            f"Mất ({len(lost)}): {', '.join(lost)}",
            f"Top-5 khác: {len(changed)}/{len(shared)} câu"]


def run(question_paths, retriever, report_path, compare_path, limit=None):
    """Returns the exit code."""
    questions = load_all(question_paths, limit)
    try:
        rows = measure_all(questions, retriever, report_path)
    except (ServiceError, EmptyIndexError) as failure:
        print(failure)
        print(f"{FIX_HINT_LABEL} {failure.hint}")
        return EXIT_FAILED
    print(f"Kết quả từng câu: {report_path}")
    for line in retrieval_lines(rows):
        print(line)
    if compare_path is not None:
        print(f"\nSo với {compare_path}:")
        for line in compare_lines(read_report(compare_path), rows):
            print(line)
    return EXIT_OK


def report_path_at(moment):
    return REPORT_FOLDER / f"retrieval-{moment.strftime('%Y-%m-%d-%H%M%S')}.jsonl"


def main(arguments):
    parser = argparse.ArgumentParser(prog="python -m eval.retrieval")
    parser.add_argument("--compare", help="file retrieval-*.jsonl của lần chạy trước")
    parser.add_argument("--limit", type=int, help="chỉ chạy N câu đầu")
    options = parser.parse_args(arguments)
    table = open_chunks(build_client(), build_sparse_embedder())
    retriever = build_retriever(table, build_embedder())
    return run(list(DEFAULT_QUESTION_FILES), retriever, report_path_at(datetime.now()), options.compare,
               options.limit)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
