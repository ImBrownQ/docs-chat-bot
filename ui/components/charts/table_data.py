"""Read a source table (markdown) into labels and number columns, so a chart shows the document's own figures.

When unsure whether a column holds numbers, it is left out: no chart is better than a wrong one."""
import re
from dataclasses import dataclass

from ui.services.chart_sources import TABLE_KIND as TABLE_KIND

SPREADSHEET_SUFFIX = ".xlsx"        # its cells are raw values: 52.125 has decimals; in the other formats 1.200 is 1200
MIN_ROWS = 2
MAX_SCALE_RATIO = 20                # columns further apart would flatten the smaller one
SEPARATOR_ROW = re.compile(r"\|[\s:|-]+\|?")
NUMBER_AND_UNIT = re.compile(r"(\(?)([-+]?\d[\d.,]*)(\)?)\s*(%|[^\W\d_][^\d]*)?")
GROUPED = re.compile(r"[1-9]\d{0,2}([.,])\d{3}(\1\d{3})*")
TOTAL_LABEL = re.compile(r"(tổng|cộng)\b", re.IGNORECASE)
CODE_HEADERS = {"stt", "tt", "no", "no."}
TIME_LABEL = re.compile(r"""
    (tháng|quý|tuần|năm|ngày|t|q)\s*\d.*       # Tháng 1, Q3
    | \d{1,2}[/-]\d{1,2}([/-]\d{2,4})?         # 01/11/2026
    | \d{1,2}[/-]\d{4}                         # 11/2026
    | (19|20)\d{2}(-w?\d{1,2})?                # 2026, 2026-W49
    """, re.IGNORECASE | re.VERBOSE)


@dataclass(frozen=True)
class Column:
    name: str
    unit: str
    values: tuple           # one per label; None for an empty cell


@dataclass(frozen=True)
class TableData:
    labels: tuple
    columns: tuple
    has_total: bool         # a total row was left out


def plain_number(digits, dot_is_decimal):
    """"1.234,5" → "1234.5"; None when the marks can be read in two ways."""
    if "." in digits and "," in digits:
        decimal_mark = max(".,", key=digits.rfind)
        thousands_mark = "," if decimal_mark == "." else "."
        whole, _mark, decimals = digits.rpartition(decimal_mark)
        if decimal_mark in whole or not GROUPED.fullmatch(whole) or not decimals:
            return None
        return whole.replace(thousands_mark, "") + "." + decimals
    grouped = GROUPED.fullmatch(digits)
    mark_count = digits.count(".") + digits.count(",")
    if grouped and mark_count > 1:
        return digits.replace(grouped.group(1), "")
    if grouped and "," in digits:
        return None                         # 1,234: English thousands or Vietnamese decimals
    if grouped and not dot_is_decimal:
        return digits.replace(".", "")
    if mark_count > 1:
        return None
    return digits.replace(",", ".")


def read_number(text, dot_is_decimal):
    """(number, unit), or None when the text is not surely a number."""
    match = NUMBER_AND_UNIT.fullmatch(text.replace("*", "").strip())
    if match is None:
        return None
    opening, signed_digits, closing, unit = match.groups()
    if bool(opening) != bool(closing):
        return None
    digits = signed_digits.lstrip("+-")
    if len(digits) > 1 and digits.startswith("0") and digits[1].isdigit():
        return None                         # 00017 is a code
    plain = plain_number(digits, dot_is_decimal)
    if plain is None:
        return None
    value = float(plain) if "." in plain else int(plain)
    if opening or signed_digits.startswith("-"):
        value = -value
    return value, (unit or "").strip()


def table_rows(text):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|") or SEPARATOR_ROW.fullmatch(line):
            continue
        cells = [cell.replace("*", "").strip() for cell in line.strip("|").split("|")]
        is_title = len(cells) > 1 and len(set(cells)) == 1      # a merged cell is repeated in every column
        if not is_title:
            rows.append(cells)
    return rows


def read_column(name, cells, dot_is_decimal):
    if not name or name.casefold() in CODE_HEADERS:
        return None
    values = []
    units = set()
    for cell in cells:
        if not cell:
            values.append(None)
            continue
        number = read_number(cell, dot_is_decimal)
        if number is None:
            return None
        values.append(number[0])
        units.add(number[1])
    number_count = len(values) - values.count(None)
    if number_count < MIN_ROWS or len(units) != 1:
        return None
    return Column(name, units.pop(), tuple(values))


def read_table(chunk):
    """None when the chunk holds no table that makes an honest chart."""
    return read_table_parts([chunk])


def part_key(item):
    """Chunks with a table_part sort by it; the others keep their original order after them."""
    position, chunk = item
    if chunk.table_part is None:
        return (1, position)
    return (0, chunk.table_part)


def part_order(numbered_chunks):
    return sorted(numbered_chunks, key=part_key)


def joined_rows(chunks):
    """(header, body_rows, has_total), or None when a row does not fit the header."""
    header = None
    body = []
    has_total = False
    for _position, chunk in part_order(list(enumerate(chunks))):
        rows = table_rows(chunk.text)
        if not rows:
            continue
        if header is None:
            header, rows = rows[0], rows[1:]
        elif rows[0] == header:
            rows = rows[1:]
        for row in rows:
            if len(row) != len(header):
                return None
            if TOTAL_LABEL.match(row[0]):
                has_total = True
                continue
            body.append(row)
    if header is None:
        return None
    return header, body, has_total


def read_table_parts(chunks):
    """Merge the parts of one logical table, in part order, into TableData or None."""
    if not chunks or any(TABLE_KIND not in chunk.element_kinds for chunk in chunks):
        return None
    joined = joined_rows(chunks)
    if joined is None:
        return None
    header, body, has_total = joined
    labels = tuple(row[0] for row in body)
    if len(labels) < MIN_ROWS or len(set(labels)) != len(labels) or "" in labels:
        return None
    dot_is_decimal = chunks[0].source.lower().endswith(SPREADSHEET_SUFFIX)
    columns = []
    for index, name in enumerate(header[1:], start=1):
        column = read_column(name, [row[index] for row in body], dot_is_decimal)
        if column is not None and name not in [other.name for other in columns]:
            columns.append(column)
    if not columns:
        return None
    return TableData(labels, tuple(columns), has_total=has_total)


def largest(column):
    return max(abs(value) for value in column.values if value is not None)


def fits_one_axis(columns):
    if len({column.unit for column in columns}) > 1:
        return False
    sizes = [largest(column) for column in columns]
    return max(sizes) <= MAX_SCALE_RATIO * min(sizes)


def has_time_labels(labels):
    return all(TIME_LABEL.fullmatch(label) for label in labels)
