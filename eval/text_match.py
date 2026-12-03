import re

from ingestion.text_cleaning import clean_text

THOUSANDS_SEPARATOR = re.compile(r"(?<=\d)[.,](?=\d{3}(?!\d))")


def normalize_for_match(text):
    """NFC, single spaces, and no thousands separators, so '180.000' equals the manifest's 180000."""
    return THOUSANDS_SEPARATOR.sub("", clean_text(text))


def contains_evidence(text, evidence):
    """Whole-token match: '46' is not found inside '146' or '4,46'."""
    needle = re.escape(normalize_for_match(evidence))
    pattern = rf"(?<!\w)(?<!\d[.,]){needle}(?!\w)(?![.,]\d)"
    return re.search(pattern, normalize_for_match(text)) is not None


def contains_all(text, evidence_list):
    if not evidence_list:
        return False
    for evidence in evidence_list:
        if not contains_evidence(text, evidence):
            return False
    return True
