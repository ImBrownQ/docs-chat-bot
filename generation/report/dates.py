"""Parse expiry dates out of report cells so facts can compare them."""
import re
from datetime import date

from generation.report.periods import NUMBER_WORDS, PERIOD_OPTIONS

DATE_PATTERN = re.compile(r"(\d{1,2})\s*(?:/|tháng)\s*(\d{1,2})\s*(?:/|năm)\s*(\d{4})", re.IGNORECASE)
DURATION_PATTERN = re.compile(
    r"(?<!\w)(?:\d+|" + NUMBER_WORDS + r")"
    r"(?:\s+(?:\d+|" + NUMBER_WORDS + r"))*\s*"
    r"(?:" + PERIOD_OPTIONS + r")(?!\w)",
    re.IGNORECASE,
)
UNTIL_DATE_PREFIX = re.compile(
    r"(?:^|[^\w])(?:"
    r"đến(?:\s+hết)?"
    r"|hết\s+hạn"
    r"|kết\s+thúc"
    r"|chấm\s+dứt"
    r")"
    r"(?:\s+vào)?(?:\s+ngày)?\s*[:,-]?\s*$",
    re.IGNORECASE,
)
START_DATE_PREFIX = re.compile(
    r"(?:^|[^\w])(?:"
    r"từ(?:\s+ngày)?(?:\s+ký)?"
    r"|bắt\s+đầu(?:\s+(?:từ|ngày)(?:\s+ngày)?)?"
    r"|(?:có\s+)?hiệu\s+lực(?:\s+(?:từ|ngày)(?:\s+ngày)?)?"
    r"|ký\s+ngày"
    r"|ngày\s+ký"
    r")\s*[:,-]?\s*$",
    re.IGNORECASE,
)
NOTICE_BEFORE_PATTERN = re.compile(
    r"(?<!\w)(?:báo|thông\s+báo)\s+trước\s+(?:ít\s+nhất\s+)?"
    r"(?:\d+|" + NUMBER_WORDS + r")"
    r"(?:\s+(?:\d+|" + NUMBER_WORDS + r"))*\s*"
    r"(?:" + PERIOD_OPTIONS + r")(?!\w)",
    re.IGNORECASE,
)


def blank_matches(text, matches):
    chars = list(text)
    for match in matches:
        start, end = match.span()
        chars[start:end] = " " * (end - start)
    return "".join(chars)


def single_date_value(text, matches, date_match):
    match, parsed = date_match
    head = text[:match.start()]
    if UNTIL_DATE_PREFIX.search(head):
        return parsed
    if START_DATE_PREFIX.search(head):
        return None
    outside_dates = blank_matches(text, matches)
    notice_matches = list(NOTICE_BEFORE_PATTERN.finditer(outside_dates))
    without_notices = blank_matches(outside_dates, notice_matches)
    if DURATION_PATTERN.search(without_notices):
        return None
    return parsed


def parse_date(text):
    matches = list(DATE_PATTERN.finditer(text))
    dates = []
    for match in matches:
        day, month, year = (int(part) for part in match.groups())
        try:
            parsed = date(year, month, day)
        except ValueError:
            continue
        dates.append((match, parsed))
    if not dates:
        return None
    if len(dates) == 1:
        return single_date_value(text, matches, dates[0])
    return max(parsed for _match, parsed in dates)
