"""python -m eval.compare <raw_output.json> [parser ...]
Runs the named parsers (default: all) on the question sources, merges them into the raw output
file and prints comparison tables for every parser stored there."""
import json
import os
import sys
from dataclasses import asdict

from eval.element_coverage import parse_sources
from eval.parsers import ALL_PARSERS, ParseOutput
from eval.question import load_questions
from eval.run import DATA_DIRECTORY, GOLDEN_QUESTIONS, SAMPLE_QUESTIONS
from eval.summary import all_formats, cost_table, count_table, kind_table, miss_table


def select_parsers(names):
    if not names:
        return list(ALL_PARSERS)
    by_name = {parser.name: parser for parser in ALL_PARSERS}
    unknown = [name for name in names if name not in by_name]
    if unknown:
        raise ValueError(f"unknown parsers {unknown}, choose from {list(by_name)}")
    return [by_name[name] for name in names]


def print_section(title, lines):
    print(f"\n### {title}\n")
    print("\n".join(lines))


def print_tables(questions, runs):
    for requires in ("text", "ocr"):
        print_section(f"Câu cần {requires}", count_table(questions, runs, requires))
    for file_format in all_formats(questions):
        print_section(f"Câu text theo loại, {file_format}", kind_table(questions, runs, file_format))
    print_section("Vì sao trượt (câu text)", miss_table(questions, runs))
    print_section("Khối, thời gian, lỗi", cost_table(runs))


def to_records(run):
    return {source: asdict(output) for source, output in run.items()}


def from_records(records):
    return {source: ParseOutput(**record) for source, record in records.items()}


def save_runs(all_runs, path):
    records = {}
    for set_name, runs in all_runs.items():
        records[set_name] = {name: to_records(run) for name, run in runs.items()}
    with open(path, "w", encoding="utf-8") as file:
        json.dump(records, file, ensure_ascii=False, indent=1)


def load_runs(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as file:
        records = json.load(file)
    all_runs = {}
    for set_name, runs in records.items():
        all_runs[set_name] = {name: from_records(run) for name, run in runs.items()}
    return all_runs


def main(output_path, *names):
    parsers = select_parsers(list(names))
    all_runs = load_runs(output_path)
    for path in (GOLDEN_QUESTIONS, SAMPLE_QUESTIONS):
        questions = load_questions(path)
        runs = all_runs.setdefault(path, {})
        for parser in parsers:
            print(f"running {parser.name}...", file=sys.stderr, flush=True)
            runs[parser.name] = parse_sources(questions, DATA_DIRECTORY, parser)
            save_runs(all_runs, output_path)
        print(f"\n## {path}")
        print_tables(questions, runs)


if __name__ == "__main__":
    main(*sys.argv[1:])
