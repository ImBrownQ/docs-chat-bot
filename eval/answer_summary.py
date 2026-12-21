"""Markdown tables over the per-question rows of eval.answer_metrics."""
from eval.answer_metrics import OUT_OF_SCOPE
from eval.summary import UNSUPPORTED, table_header, table_row

ALL_IN_SCOPE = "trong tài liệu"
COLUMNS = ["câu", "tìm ra", "đủ bằng chứng", "bằng chứng TB", "đúng file", "có [n]", "không tìm thấy", "lỗi", "giây TB"]
RATE_FIELDS = ("retrieved", "answer_correct")
LATER_RATE_FIELDS = ("cited_right_source", "cited", "not_found")
CROSS_LABELS = {True: "tìm ra", False: "không tìm ra"}
ERROR_WARNING = "⚠ {count} câu lỗi không được tính vào các tỉ lệ (xem cột lỗi)."


def rate_cell(rows, field):
    """'hits/measured'; rows without the score (errors, out of scope) are left out."""
    measured = [row for row in rows if row[field] is not None]
    if not measured:
        return UNSUPPORTED
    hits = [row for row in measured if row[field]]
    return f"{len(hits)}/{len(measured)}"


def mean_cell(rows, field, digits):
    values = [row[field] for row in rows if row[field] is not None]
    if not values:
        return UNSUPPORTED
    return f"{sum(values) / len(values):.{digits}f}"


def score_cells(rows):
    cells = [len(rows)]
    for field in RATE_FIELDS:
        cells.append(rate_cell(rows, field))
    cells.append(mean_cell(rows, "answer_evidence", 2))
    for field in LATER_RATE_FIELDS:
        cells.append(rate_cell(rows, field))
    errors = [row for row in rows if row["error"]]
    cells.append(len(errors))
    cells.append(mean_cell(rows, "seconds", 1))
    return cells


def group_table(rows, field):
    groups = sorted({row[field] for row in rows})
    lines = table_header([field, *COLUMNS])
    for group in groups:
        members = [row for row in rows if row[field] == group]
        lines.append(table_row([group, *score_cells(members)]))
    return lines


def cross_table(rows):
    """Found the evidence × answered right: tells a retrieval miss from a prompt or model miss."""
    scored = [row for row in rows if row["retrieved"] is not None]
    lines = table_header(["", "đủ bằng chứng", "thiếu"])
    for retrieved in (True, False):
        same_retrieval = [row for row in scored if row["retrieved"] is retrieved]
        right = [row for row in same_retrieval if row["answer_correct"]]
        lines.append(table_row([CROSS_LABELS[retrieved], len(right), len(same_retrieval) - len(right)]))
    return lines


def judge_lines(rows, model):
    """judge_correct per judged kind, next to string matching on the same rows."""
    judged = [row for row in rows if row.get("judge_correct") is not None]
    lines = [f"LLM chấm ({model}):", *table_header(["kind", "LLM: đúng", "chuỗi: đủ bằng chứng"])]
    for kind in sorted({row["kind"] for row in judged}):
        members = [row for row in judged if row["kind"] == kind]
        lines.append(table_row([kind, rate_cell(members, "judge_correct"), rate_cell(members, "answer_correct")]))
    return lines


def summary_lines(rows):
    in_scope = [row for row in rows if row["kind"] != OUT_OF_SCOPE]
    lines = table_header(["", *COLUMNS])
    lines.append(table_row([ALL_IN_SCOPE, *score_cells(in_scope)]))
    lines.append("")
    lines.extend(group_table(in_scope, "requires"))
    lines.append("")
    lines.extend(group_table(rows, "kind"))
    lines.append("")
    lines.extend(cross_table(rows))
    errors = [row for row in rows if row["error"]]
    if errors:
        lines.append("")
        lines.append(ERROR_WARNING.format(count=len(errors)))
    return lines
