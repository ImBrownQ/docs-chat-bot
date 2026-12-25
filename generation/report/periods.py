"""Period wording, patterns and checks shared by amount and date parsing."""
import re

PERIOD_WORDS = ("tháng", "quý", "năm", "ngày", "tuần", "kỳ")
PERIOD_OPTIONS = "|".join(PERIOD_WORDS)
PERIOD_EXTRA_WORDS = ("giờ", "đêm", "lần", "phút")
PERIOD_MARKER_OPTIONS = PERIOD_OPTIONS + "|" + "|".join(PERIOD_EXTRA_WORDS)
PERIOD_PREFIX_WORDS = "mỗi|một|hàng|hằng|theo"
NUMBER_WORDS = "một|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|mười|mươi|trăm|nghìn|triệu|linh|lẻ|mốt|rưỡi"
PERIOD_COUNT = r"(?:\d+|" + NUMBER_WORDS + r")(?:\s+(?:\d+|" + NUMBER_WORDS + r"))*"
PERIOD_COUNT_PREFIX = r"(?:(?:" + PERIOD_COUNT + r"|" + PERIOD_PREFIX_WORDS + r")\s+)?"
PERIOD_START_PATTERN = re.compile(
    r"^(?:/|(?:" + PERIOD_OPTIONS + r")(?![^\W\d_]))", re.IGNORECASE
)
PERIOD_SLASH_PATTERN = re.compile(
    r"/\s*(?:\d+\s*)?(?:" + PERIOD_MARKER_OPTIONS + r")(?![^\W\d_])", re.IGNORECASE
)
PERIOD_PREFIX_PATTERN = re.compile(
    r"(?<!\w)(?:" + PERIOD_PREFIX_WORDS + r")\s+(?:\d+\s*)?(?:" + PERIOD_MARKER_OPTIONS + r")(?![^\W\d_])",
    re.IGNORECASE,
)
PERIOD_FOR_PATTERN = re.compile(
    r"(?<!\w)cho\s+\d+\s*(?:" + PERIOD_OPTIONS + r")(?!\w)", re.IGNORECASE
)
PERIOD_LABEL_PATTERN = re.compile(
    r"(?<![\w/])" + PERIOD_COUNT_PREFIX + r"(?:" + PERIOD_MARKER_OPTIONS + r")\s*[:,-]?\s*$",
    re.IGNORECASE,
)
PERIOD_PHRASE_PATTERN = re.compile(
    PERIOD_COUNT_PREFIX + r"(?:" + PERIOD_MARKER_OPTIONS + r")",
    re.IGNORECASE,
)
PERIOD_TAIL_PATTERN = re.compile(
    r"^" + PERIOD_COUNT_PREFIX + r"(?:" + PERIOD_MARKER_OPTIONS + r")(?:\s*[:,-]\s*|\s*$)",
    re.IGNORECASE,
)
BRACKET_PATTERN = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]")


def normalized_period(text):
    if not text:
        return ""
    folded = text.casefold()
    numbers = re.findall(r"\d+", folded)
    for word in PERIOD_WORDS:
        if word in folded:
            if not numbers:
                return word
            count = int(numbers[0])
            if count == 1:
                return word
            return f"{count} {word}"
    return ""


def has_bracketed_period(text):
    for match in BRACKET_PATTERN.finditer(text):
        content = match.group(1)
        if content is None:
            content = match.group(2)
        if PERIOD_PHRASE_PATTERN.fullmatch(content.strip()):
            return True
        if PERIOD_PREFIX_PATTERN.search(content):
            return True
        if PERIOD_SLASH_PATTERN.search(content):
            return True
    return False


def unparsed_period(text, match):
    head = text[:match.start()]
    tail = text[match.end():].lstrip()
    if PERIOD_LABEL_PATTERN.search(head):
        return True
    if has_bracketed_period(text):
        return True
    if not tail:
        return False
    if PERIOD_START_PATTERN.match(tail):
        return True
    if PERIOD_TAIL_PATTERN.match(tail):
        return True
    if PERIOD_LABEL_PATTERN.search(tail):
        return True
    if PERIOD_SLASH_PATTERN.search(tail):
        return True
    if PERIOD_PREFIX_PATTERN.search(tail):
        return True
    return bool(PERIOD_FOR_PATTERN.search(tail))
