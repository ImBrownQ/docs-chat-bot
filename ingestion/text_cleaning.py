import re
import unicodedata

LIGATURE_CHARS = "ﬀﬁﬂﬃﬄﬅﬆ"
LIGATURE_TABLE = {ord(char): unicodedata.normalize("NFKC", char) for char in LIGATURE_CHARS}
INVISIBLE_PATTERN = re.compile("[\u200b‌‍⁠﻿­]")
CONTROL_PATTERN = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f]")
BAD_CHAR_PATTERN = re.compile("[�-]")
MAX_BAD_CHAR_RATIO = 0.1


def clean_text(text):
    """NFC-normalize, drop invisible/control chars, expand ligatures, collapse whitespace."""
    text = text.translate(LIGATURE_TABLE)
    text = unicodedata.normalize("NFC", text)
    text = INVISIBLE_PATTERN.sub("", text)
    text = CONTROL_PATTERN.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def is_garbled(text):
    """True when too many characters are replacement/private-use chars (broken font mapping)."""
    visible_chars = [char for char in text if not char.isspace()]
    if not visible_chars:
        return False
    bad_chars = BAD_CHAR_PATTERN.findall(text)
    return len(bad_chars) / len(visible_chars) > MAX_BAD_CHAR_RATIO
