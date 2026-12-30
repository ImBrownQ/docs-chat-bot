"""Markdown tables comparing parser runs. A run is {source: ParseOutput}."""
import os
from collections import Counter

from eval.diagnosis import diagnose
from eval.markdown_units import unit_stats

MISS_CAUSES = ("split", "altered", "absent")
UNSUPPORTED = "—"


def format_of(source):
    return os.path.splitext(source)[1].lstrip(".")


def all_formats(questions):
    return sorted({format_of(question.source) for question in questions})


def diagnose_all(questions, run):
    """{question id: diagnosis} for the questions whose source this run parsed."""
    diagnoses = {}
    for question in questions:
        if question.source in run:
            diagnoses[question.id] = diagnose(question, run[question.source].units)
    return diagnoses


def table_header(columns):
    return ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]


def table_row(cells):
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def group_names(rows):
    names = []
    for row in rows:
        if row["group"] not in names:
            names.append(row["group"])
    return names


def score_cell(questions, diagnoses):
    measured = [question for question in questions if question.id in diagnoses]
    if not measured:
        return UNSUPPORTED
    hits = [question for question in measured if diagnoses[question.id] == "hit"]
    return f"{len(hits)}/{len(measured)}"


def of_format(questions, file_format):
    return [question for question in questions if format_of(question.source) == file_format]


def count_table(questions, runs, requires):
    """Hits per parser and file format, for the questions with one requirement."""
    wanted = [question for question in questions if question.requires == requires]
    formats = all_formats(wanted)
    lines = table_header(["parser", *formats, "tổng"])
    for name, run in runs.items():
        diagnoses = diagnose_all(wanted, run)
        cells = [score_cell(of_format(wanted, file_format), diagnoses) for file_format in formats]
        lines.append(table_row([name, *cells, score_cell(wanted, diagnoses)]))
    return lines


def kind_table(questions, runs, file_format):
    wanted = [question for question in of_format(questions, file_format) if question.requires == "text"]
    kinds = sorted({question.kind for question in wanted})
    lines = table_header(["parser", *kinds])
    for name, run in runs.items():
        diagnoses = diagnose_all(wanted, run)
        if not diagnoses:
            continue
        cells = []
        for kind in kinds:
            cells.append(score_cell([question for question in wanted if question.kind == kind], diagnoses))
        lines.append(table_row([name, *cells]))
    return lines


def miss_table(questions, runs):
    """Why text questions missed, per parser and format."""
    wanted = [question for question in questions if question.requires == "text"]
    lines = table_header(["parser", "định dạng", *MISS_CAUSES])
    for name, run in runs.items():
        diagnoses = diagnose_all(wanted, run)
        for file_format in all_formats(wanted):
            causes = Counter()
            for question in of_format(wanted, file_format):
                causes[diagnoses.get(question.id)] += 1
            if sum(causes[cause] for cause in MISS_CAUSES):
                lines.append(table_row([name, file_format, *[causes[cause] for cause in MISS_CAUSES]]))
    return lines


def outputs_of_format(run, file_format):
    return {source: output for source, output in run.items() if format_of(source) == file_format}


def cost_table(runs):
    lines = table_header(["parser", "định dạng", "file", "số khối", "trung vị", "dài nhất", "giây", "lỗi"])
    for name, run in runs.items():
        for file_format in sorted({format_of(source) for source in run}):
            outputs = outputs_of_format(run, file_format)
            units = {source: output.units for source, output in outputs.items()}
            count, median_length, longest = unit_stats(units)
            seconds = sum(output.seconds for output in outputs.values())
            errors = [output for output in outputs.values() if output.error]
            lines.append(table_row([name, file_format, len(outputs), count, median_length, longest,
                                    f"{seconds:.2f}", len(errors)]))
    return lines
