"""Highlights computed from the extracted table, never from model arithmetic."""
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from generation.report.models import MAX_HIGHLIGHTS, NOT_IN_DOCUMENT, ReportHighlight

AMOUNT_PATTERN = re.compile(
    r"(?<![\w/.,])"
    r"(?P<digits>\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"
    r"\s*(?P<scale>triệu|nghìn|ngàn)?\s*"
    r"(?P<currency>đồng|vnđ|vnd|đô la|đô|đ|usd|euro|eur|gbp|£|€|\$)?(?!\w)"
    r"(?P<period>\s*/\s*(?:tháng|quý|năm|ngày)|\s*(?:mỗi|một)\s*(?:tháng|quý|năm|ngày))?",
    re.IGNORECASE,
)
GROUPED_NUMBER = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")
DATE_PATTERN = re.compile(r"(\d{1,2})\s*(?:/|tháng)\s*(\d{1,2})\s*(?:/|năm)\s*(\d{4})", re.IGNORECASE)
SCALE = {"triệu": 1_000_000, "nghìn": 1_000, "ngàn": 1_000}
CURRENCIES = {
    "đồng": "VND",
    "vnđ": "VND",
    "vnd": "VND",
    "đ": "VND",
    "usd": "USD",
    "đô la": "USD",
    "đô": "USD",
    "$": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "€": "EUR",
    "gbp": "GBP",
    "£": "GBP",
}
PERIOD_WORDS = ("tháng", "quý", "năm", "ngày")
AMOUNT_FLOOR = 1000             # a plain number under this is not treated as money without a unit


@dataclass(frozen=True)
class Amount:
    value: float
    currency: str
    period: str


def document_label(row):
    return row.title or Path(row.source).name


def join_names(names):
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " và " + names[-1]


def citations(numbers):
    return " ".join(f"[{number}]" for number in numbers)


def amount_number(digits, scale):
    if GROUPED_NUMBER.match(digits):
        number = float(digits.replace(".", "").replace(",", ""))
    else:
        number = float(digits.replace(",", "."))
    if scale:
        number *= SCALE[scale.casefold()]
    return number


def normalized_currency(text):
    if not text:
        return ""
    return CURRENCIES.get(text.casefold().strip(), "")


def normalized_period(text):
    if not text:
        return ""
    folded = text.casefold()
    for word in PERIOD_WORDS:
        if word in folded:
            return word
    return folded


def parse_amount_detail(text):
    amounts = []
    for match in AMOUNT_PATTERN.finditer(text):
        digits = match.group("digits")
        scale = match.group("scale")
        currency_text = match.group("currency")
        if not (any(mark in digits for mark in ".,") or scale or currency_text):
            continue
        number = amount_number(digits, scale)
        if number < AMOUNT_FLOOR:
            continue
        currency = normalized_currency(currency_text)
        period = normalized_period(match.group("period"))
        amounts.append(Amount(number, currency, period))
    if len(amounts) != 1:
        return None
    return amounts[0]


def parse_amount(text):
    amount = parse_amount_detail(text)
    if amount is None:
        return None
    return amount.value


def parse_date(text):
    dates = []
    for match in DATE_PATTERN.finditer(text):
        day, month, year = (int(part) for part in match.groups())
        try:
            dates.append(date(year, month, day))
        except ValueError:
            continue
    if not dates:
        return None
    return max(dates)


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
        units = {(amount.currency, amount.period) for _index, amount in amounts}
        if len(units) != 1:
            return []
        top = max(amount.value for _index, amount in amounts)
        winners = [found_rows[index] for index, amount in amounts if amount.value == top]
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
