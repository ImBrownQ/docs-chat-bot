"""python -m eval.run          validate the question files and measure the project parser by unit coverage
python -m eval.run build    regenerate golden_questions.json from the dataset manifest first"""
import json
import os
import sys

from eval.element_coverage import measure_coverage, parse_sources, units_of
from eval.golden_builder import build_questions
from eval.markdown_units import unit_stats
from eval.parsers import LOCAL_PARSERS
from eval.question import load_questions, save_questions
from eval.report import coverage_table
from eval.validation import find_unsupported

DATA_DIRECTORY = "data"
GOLDEN_FOLDER = "golden_enterprise"
GOLDEN_QUESTIONS = "eval/golden_questions.json"
SAMPLE_QUESTIONS = "eval/sample_questions.json"


def build_golden():
    manifest_path = os.path.join(DATA_DIRECTORY, GOLDEN_FOLDER, "manifest.json")
    with open(manifest_path, encoding="utf-8") as file:
        manifest = json.load(file)
    save_questions(build_questions(manifest["files"], GOLDEN_FOLDER), GOLDEN_QUESTIONS)


def report_parser(parser, questions):
    units_by_source = units_of(parse_sources(questions, DATA_DIRECTORY, parser))
    results = measure_coverage(questions, units_by_source)
    count, median_length, longest = unit_stats(units_by_source)
    print(f"\n  [{parser.name}] coverage {sum(results.values())}/{len(results)} | "
          f"units {count}, median {median_length} chars, longest {longest}")
    for line in coverage_table(questions, results):
        print(f"    {line}")
    for question in questions:
        if question.requires == "text" and results.get(question.id) is False:
            print(f"    miss {question.id}: {question.evidence}")


def report(path):
    questions = load_questions(path)
    unsupported = find_unsupported(questions, DATA_DIRECTORY)
    print(f"\n=== {path}: {len(questions)} questions, {len(unsupported)} unsupported")
    for identifier, missing in unsupported.items():
        print(f"  unsupported {identifier}: {missing}")
    for parser in LOCAL_PARSERS:
        report_parser(parser, questions)


def main(arguments):
    if "build" in arguments:
        build_golden()
    for path in (GOLDEN_QUESTIONS, SAMPLE_QUESTIONS):
        if os.path.exists(path):
            report(path)


if __name__ == "__main__":
    main(sys.argv[1:])
