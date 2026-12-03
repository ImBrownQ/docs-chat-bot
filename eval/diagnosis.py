"""Why a question missed: split across units, written differently, or not extracted at all."""
import re
import unicodedata

from eval.element_coverage import is_in_one_unit
from eval.text_match import contains_all

TRAILING_ZERO = re.compile(r"(?<=\d)\.0(?!\d)")
DASHES = re.compile("[\u2010-\u2015\u2212]")


def loosen(text):
    """Ignore case, Vietnamese diacritics, dash variants and '.0' on whole numbers.
    Only used to explain misses; it never turns a miss into a hit."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    letters = [char for char in decomposed if unicodedata.category(char) != "Mn"]
    plain = DASHES.sub("-", "".join(letters))
    return TRAILING_ZERO.sub("", plain)


def diagnose(question, units):
    """'hit' | 'split' | 'altered' | 'absent'"""
    if is_in_one_unit(question, units):
        return "hit"
    joined = " ".join(units)
    if contains_all(joined, question.evidence):
        return "split"
    loose_evidence = [loosen(evidence) for evidence in question.evidence]
    if contains_all(loosen(joined), loose_evidence):
        return "altered"
    return "absent"
