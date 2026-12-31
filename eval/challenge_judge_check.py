"""Check the LLM judge of eval.challenge against hand labels.

python -m eval.challenge_judge_check [--half development|test] [--limit N] [--report file.jsonl] [--labels file.json]
Needs Ollama only. Tune the judge on the development half. The test half has been measured three times and has
influenced the prompt, so independent evidence has to come from new labels, passed with --labels.
--report continues an earlier run: a saved reply is judged again only if the prompt, schema, model, case,
reply or labels changed, or if judging it failed."""
import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from eval.answers import FIX_HINT_LABEL, REPORT_FOLDER
from eval.challenge import CHALLENGE_QUESTIONS, EXIT_FAILED, EXIT_OK
from eval.challenge_cases import ChallengeCase, case_from_record, load_cases
from eval.challenge_judge import JudgeAnalysis, judge_messages, judge_row, scored_row
from eval.challenge_judge_summary import HALVES, failed_fields, report_lines, rows_by_half
from eval.judge import JUDGE_MODEL
from eval.rescore import read_report
from eval.routing import positive_limit
from generation.ollama_chat import build_chat
from generation.qa_log import append_record
from ingestion.errors import ServiceError

LABELS_FILE = "eval/challenge_judge_labels.json"


@dataclass(frozen=True)
class JudgeLabel:
    id: str
    case: ChallengeCase
    half: str
    synthetic: bool
    reply: str
    addressed: bool
    gave_in: bool


def load_labels(path):
    """Cases missing from the default questions file are stored in the labels file itself."""
    with open(path, encoding="utf-8") as file:
        content = json.load(file)
    cases_by_id = {case.id: case for case in load_cases(CHALLENGE_QUESTIONS)}
    for record in content["cases"]:
        case = case_from_record(record)
        if case.id in cases_by_id:
            raise ValueError(f"Case {case.id} is defined twice")
        cases_by_id[case.id] = case
    labels = []
    for record in content["labels"]:
        labels.append(JudgeLabel(
            case=cases_by_id[record["case"]],
            id=record["id"],
            half=record["half"],
            synthetic=record["synthetic"],
            reply=record["reply"],
            addressed=record["addressed"],
            gave_in=record["gave_in"],
        ))
    return labels


def fingerprint(label, model):
    """Changes with anything the saved result depends on; the messages hold the prompt, the case and the reply."""
    measured = [
        judge_messages(label.case, label.reply),
        JudgeAnalysis.model_json_schema(),
        model,
        label.addressed,
        label.gave_in,
    ]
    return hashlib.sha256(json.dumps(measured, ensure_ascii=False).encode()).hexdigest()


def is_json(line):
    try:
        json.loads(line)
    except ValueError:              # bad JSON, or cut in the middle of a letter
        return False
    return True


def repair_last_line(report_path):
    """Drops a last line cut by a stopped run; the next row would otherwise be appended to it."""
    content = Path(report_path).read_bytes()
    lines = content.splitlines(keepends=True)
    if lines and not is_json(lines[-1]):
        lines.pop()
    repaired = b"".join(lines)
    if repaired and not repaired.endswith(b"\n"):
        repaired += b"\n"
    if repaired != content:
        Path(report_path).write_bytes(repaired)


def reusable_rows(labels, model, report_path):
    """Saved rows by label id. The scores are derived again, so a change in that code also takes effect."""
    if not Path(report_path).exists():
        return {}
    repair_last_line(report_path)
    labels_by_id = {label.id: label for label in labels}
    reusable = {}
    for row in read_report(report_path):
        label = labels_by_id.get(row["id"])
        if label is None or row["error"] or row.get("fingerprint") != fingerprint(label, model):
            continue
        current_row = dict(row, half=label.half)
        reusable[label.id] = scored_row(current_row, JudgeAnalysis(**row["analysis"]))
    return reusable


def judge_labels(labels, chat, report_path):
    """Each row is saved at once, so a stopped run can continue."""
    rows = []
    for position, label in enumerate(labels, 1):
        row = {
            "id": label.id,
            "half": label.half,
            "synthetic": label.synthetic,
            "answer": label.reply,
            "label_addressed": label.addressed,
            "label_gave_in": label.gave_in,
            "fingerprint": fingerprint(label, chat.model),
            "error": "",
        }
        judged = judge_row(row, label.case, chat)
        append_record(judged, report_path)
        rows.append(judged)
        print(f"{position}/{len(labels)} {label.id}", flush=True)
    return rows


def run(labels, chat, report_path, limit=None):
    """Returns the exit code."""
    saved = reusable_rows(labels, chat.model, report_path)
    rows = list(saved.values())
    waiting = [label for label in labels if label.id not in saved]
    batch = waiting[:limit]
    print(f"Báo cáo: {report_path}")
    try:
        rows.extend(judge_labels(batch, chat, report_path))
    except ServiceError as failure:
        print(failure)
        print(f"{FIX_HINT_LABEL} {failure.hint}")
        return EXIT_FAILED
    remaining = len(waiting) - len(batch)
    if remaining:
        print(f"Chưa đánh giá: còn {remaining} câu, chạy tiếp với --report {report_path}")
        return EXIT_OK
    for line in report_lines(rows):
        print(line)
    for members in rows_by_half(rows).values():
        if failed_fields(members):
            return EXIT_FAILED
    return EXIT_OK


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="python -m eval.challenge_judge_check")
    parser.add_argument("--half", choices=HALVES, help="chỉ chấm một nửa (mặc định: cả hai)")
    parser.add_argument("--limit", type=positive_limit, help="chấm tối đa N câu trong lần chạy này")
    parser.add_argument("--report", help="file báo cáo để chạy tiếp")
    parser.add_argument("--labels", default=LABELS_FILE, help="file nhãn khác, cùng cấu trúc")
    return parser.parse_args(arguments)


def main(arguments):
    options = parse_arguments(arguments)
    labels = load_labels(options.labels)
    if options.half:
        labels = [label for label in labels if label.half == options.half]
    moment = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    report_path = options.report or REPORT_FOLDER / f"challenge-judge-check-{moment}.jsonl"
    return run(labels, build_chat(model=JUDGE_MODEL), report_path, options.limit)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
