"""Pick the file a question names: a quoted text that is the title or the file name of exactly one stored file."""
import re
from pathlib import PurePath

from ingestion.text_cleaning import clean_text

# '...', ‘...’, “...” or "...": phones and pasted text turn straight quotes into curly ones.
# A straight single quote must stand at a word edge, so the apostrophe of "What's" does not open a quote.
QUOTED = re.compile(r"(?<!\w)'([^']+)'(?!\w)|‘([^’]+)’|“([^”]+)”|\"([^\"]+)\"")


def comparable(text):
    """Cleaned as titles are when indexing (NFC, invisible characters, whitespace), any case."""
    return clean_text(text).casefold()


def quoted_matches(text):
    """Each quoted span as (the whole quoted text with its marks, the text inside them)."""
    matches = []
    for match in QUOTED.finditer(text):
        inner = ""
        for group in match.groups():
            if group:
                inner = group
                break
        matches.append((match.group(0), inner))
    return matches


def quoted_spans(text):
    spans = []
    for match in QUOTED.finditer(text):
        spans.append(match.span())
    return spans


def quoted_phrases(question):
    phrases = []
    for _quoted, inner in quoted_matches(question):
        phrases.append(comparable(inner))
    return phrases


def file_names(source, title):
    """What a user may quote for a file: its title, or its name as the sidebar shows it (with or without folder
    and extension)."""
    path = PurePath(source)
    return {comparable(title), comparable(source), comparable(path.name), comparable(path.stem)}


def quoted_source(question, titles):
    """titles is {source: title}. A quoted text naming exactly one file gives that file. None when no quoted text
    names a file, when a name is shared by several files, or when the question names several files:
    the search then covers every file."""
    sources_by_name = {}
    for source, title in titles.items():
        for name in file_names(source, title):
            sources_by_name.setdefault(name, set()).add(source)
    named = set()
    for phrase in quoted_phrases(question):
        named.update(sources_by_name.get(phrase, set()))     # a name shared by several files names them all
    if len(named) != 1:
        return None
    return named.pop()
