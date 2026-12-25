"""Highlights computed from the extracted table, never from model arithmetic."""
from pathlib import Path

from generation.report.amounts import Amount, parse_amount, parse_amount_detail
from generation.report.dates import parse_date
from generation.report.models import MAX_HIGHLIGHTS, NOT_IN_DOCUMENT, ReportHighlight
from generation.report.periods import normalized_period

__all__ = ["Amount", "fact_highlights", "parse_amount", "parse_amount_detail", "parse_date"]


def document_label(row):
    return row.title or Path(row.source).name


def join_names(names):
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " và " + names[-1]


def citations(numbers):
    return " ".join(f"[{number}]" for number in numbers)


def all_found_parse(values, parser):
    parsed = []
    for index, value in enumerate(values):
        number = parser(value)
        if number is None:
            return None
        parsed.append((index, number))
    return parsed


def missing_highlight(field, missing_rows, found_count):
    if found_count == 0:
        return ReportHighlight(f"Không tài liệu nào ghi {field.label}", ())
    names = [document_label(row) for row, _cell in missing_rows]
    numbers = tuple(row.number for row, _cell in missing_rows)
    text = f"{join_names(names)} không ghi {field.label} {citations(numbers)}"
    return ReportHighlight(text, numbers)


def extreme_highlights(field, found_rows):
    """One fact for a field when every found value parses as money or as a date."""
    if len(found_rows) < 2:
        return []
    values = [cell.value for _row, cell in found_rows]
    amounts = all_found_parse(values, parse_amount_detail)
    if amounts is not None:
        default_period = normalized_period(field.label)
        resolved = [
            (index, Amount(amount.value, amount.currency, amount.period or default_period))
            for index, amount in amounts
        ]
        units = {(amount.currency, amount.period) for _index, amount in resolved}
        if len(units) != 1:
            return []
        top = max(amount.value for _index, amount in resolved)
        winners = [found_rows[index] for index, amount in resolved if amount.value == top]
        names = join_names([document_label(row) for row, _cell in winners])
        numbers = tuple(row.number for row, _cell in winners)
        return [ReportHighlight(
            f"{names} có {field.label} cao nhất: {winners[0][1].value} {citations(numbers)}", numbers)]
    dates = all_found_parse(values, parse_date)
    if dates is not None:
        earliest = min(value for _index, value in dates)
        winners = [found_rows[index] for index, value in dates if value == earliest]
        names = join_names([document_label(row) for row, _cell in winners])
        numbers = tuple(row.number for row, _cell in winners)
        return [ReportHighlight(
            f"{names} có {field.label} sớm nhất: {winners[0][1].value} {citations(numbers)}", numbers)]
    return []


def fact_highlights(rows, fields, limit=MAX_HIGHLIGHTS):
    """Missing-field notes first, then one highest/earliest fact per comparable field."""
    missing = []
    comparisons = []
    for cells_index, field in enumerate(fields):
        found_rows = []
        missing_rows = []
        for row in rows:
            cell = row.cells[cells_index]
            if cell.found and cell.value != NOT_IN_DOCUMENT:
                found_rows.append((row, cell))
            else:
                missing_rows.append((row, cell))
        if missing_rows:
            missing.append(missing_highlight(field, missing_rows, len(found_rows)))
        comparisons.extend(extreme_highlights(field, found_rows))
    return tuple((missing + comparisons)[:limit])
