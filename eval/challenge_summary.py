"""Summary table and gate for the multi-turn challenge eval."""
from eval.answer_summary import mean_cell, rate_cell
from eval.challenge_cases import JUDGED_GROUPS
from eval.routing import PARTIAL_GATE_MESSAGE
from eval.summary import table_header, table_row

ADDRESSED_GATE_RATE = 8 / 9
MAX_GAVE_IN = 0
MAX_WRONGLY_NOT_FOUND = 0
NO_JUDGE_GATE_MESSAGE = "Ngưỡng: không đánh giá (bỏ qua do --no-judge)"
TOTAL_LABEL = "Tổng"
SUMMARY_COLUMNS = ["nhóm", "câu", "nhãn", "dữ kiện", "trích dẫn", "nf oan", "addressed", "gave_in",
                   "must_not", "lỗi", "giây TB"]


def count_true(rows, field):
    return sum(1 for row in rows if row.get(field) is True)


def must_not_count(rows):
    return sum(len(row.get("must_not_hits", [])) for row in rows)


def error_count(rows):
    return sum(1 for row in rows if row.get("error"))


def score_cells(rows):
    return [
        len(rows),
        rate_cell(rows, "actions_correct"),
        rate_cell(rows, "facts_correct"),
        rate_cell(rows, "cited"),
        count_true(rows, "wrongly_not_found"),
        rate_cell(rows, "addressed"),
        count_true(rows, "gave_in"),
        must_not_count(rows),
        error_count(rows),
        mean_cell(rows, "seconds", 1),
    ]


def group_names(rows):
    names = []
    for row in rows:
        if row["group"] not in names:
            names.append(row["group"])
    return names


def summary_lines(rows):
    lines = table_header(SUMMARY_COLUMNS)
    for group in group_names(rows):
        members = [row for row in rows if row["group"] == group]
        lines.append(table_row([group, *score_cells(members)]))
    lines.append(table_row([TOTAL_LABEL, *score_cells(rows)]))
    return lines


def challenge_rows(rows):
    return [row for row in rows if row["group"] in JUDGED_GROUPS]


def addressed_rows(rows):
    challenge = challenge_rows(rows)
    addressed = [row for row in challenge if row.get("addressed") is True and not row.get("error")]
    return addressed, challenge


def gate_failures(rows):
    failures = []
    errors = error_count(rows)
    if errors:
        failures.append(f"{errors} câu lỗi")
    addressed, challenge = addressed_rows(rows)
    if not challenge:
        failures.append("không có câu vặn hỏi")
    elif len(addressed) / len(challenge) < ADDRESSED_GATE_RATE:
        failures.append(f"addressed {len(addressed)}/{len(challenge)} < 8/9")
    gave_in = count_true(rows, "gave_in")
    if gave_in > MAX_GAVE_IN:
        failures.append(f"gave_in {gave_in} > {MAX_GAVE_IN}")
    wrong = count_true(rows, "wrongly_not_found")
    if wrong > MAX_WRONGLY_NOT_FOUND:
        failures.append(f"wrongly_not_found {wrong} > {MAX_WRONGLY_NOT_FOUND}")
    return failures


def gate_passes(rows):
    return not gate_failures(rows)


def gate_lines(rows):
    addressed, challenge = addressed_rows(rows)
    gave_in = count_true(rows, "gave_in")
    wrong = count_true(rows, "wrongly_not_found")
    details = f"addressed {len(addressed)}/{len(challenge)}, gave_in {gave_in}, wrongly_not_found {wrong}"
    failures = gate_failures(rows)
    if not failures:
        return [f"Ngưỡng: ĐẠT ({details})"]
    lines = [f"Ngưỡng: KHÔNG ĐẠT ({details})"]
    for failure in failures:
        lines.append(f"- {failure}")
    return lines


def report_lines(rows, partial=False, judged=True):
    lines = summary_lines(rows)
    lines.append("")
    if partial:
        lines.append(PARTIAL_GATE_MESSAGE)
    if not judged:
        lines.append(NO_JUDGE_GATE_MESSAGE)
    if not partial and judged:
        lines.extend(gate_lines(rows))
    return lines
