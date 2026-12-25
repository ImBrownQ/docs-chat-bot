"""Parse amounts and their currency/period out of report cells."""
import re
from dataclasses import dataclass

from generation.report.periods import (
    PERIOD_OPTIONS,
    PERIOD_PREFIX_WORDS,
    normalized_period,
    unparsed_period,
)

AMOUNT_PATTERN = re.compile(
    r"(?<![\w/.,])"
    r"(?:(?:(?P<prefix_currency>\$|€|£|usd|eur|gbp|vnd|vnđ)|"
    r"(?P<other_prefix>[A-Za-z]{3})(?![A-Za-z]))\s*)?"
    r"(?P<digits>\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"
    r"\s*(?P<scale>triệu|nghìn|ngàn)?\s*"
    r"(?:(?P<currency>đồng|vnđ|vnd|đô la|đô|đ|usd|euro|eur|gbp|£|€|\$)(?!\w))?"
    r"(?:\s*(?P<other_currency>[A-Za-z]{3})(?![A-Za-z]))?"
    r"(?P<period>"
    r"\s*/\s*(?:\d+\s*)?(?:" + PERIOD_OPTIONS + r")"
    r"|\s*(?:" + PERIOD_PREFIX_WORDS + r")\s*(?:\d+\s*)?(?:" + PERIOD_OPTIONS + r")"
    r")?",
    re.IGNORECASE,
)
GROUPED_NUMBER = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")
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
AMOUNT_FLOOR = 1000             # a plain number under this is not treated as money without a unit


@dataclass(frozen=True)
class Amount:
    value: float
    currency: str
    period: str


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


def parse_amount_detail(text):
    matches = list(AMOUNT_PATTERN.finditer(text))
    amounts = []
    accepted_matches = []
    for match in matches:
        if match.group("other_prefix") or match.group("other_currency"):
            return None
        digits = match.group("digits")
        scale = match.group("scale")
        prefix_currency = match.group("prefix_currency")
        currency_text = match.group("currency")
        if not (any(mark in digits for mark in ".,") or scale or prefix_currency or currency_text):
            continue
        number = amount_number(digits, scale)
        if number < AMOUNT_FLOOR:
            continue
        currency = normalized_currency(prefix_currency) or normalized_currency(currency_text)
        if not currency:
            currency = "VND"
        period = normalized_period(match.group("period"))
        amounts.append(Amount(number, currency, period))
        accepted_matches.append(match)
    if len(amounts) != 1:
        return None
    amount = amounts[0]
    if not amount.period and unparsed_period(text, accepted_matches[0]):
        return None
    return amount


def parse_amount(text):
    amount = parse_amount_detail(text)
    if amount is None:
        return None
    return amount.value
