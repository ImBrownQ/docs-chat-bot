"""Names people recognise for the stored files, instead of their paths. titles is {source: title}."""
from collections import Counter
from pathlib import PurePath


def is_readable(source, title, title_counts):
    """A title several files share, or one that only repeats the file name, does not help to tell files apart."""
    return bool(title) and title_counts[title] == 1 and title != PurePath(source).stem


def readable_stem(source):
    return PurePath(source).stem.replace("_", " ")


def readable_titles(titles):
    title_counts = Counter(titles.values())
    return [title for source, title in sorted(titles.items()) if is_readable(source, title, title_counts)]


def display_names(titles):
    title_counts = Counter(titles.values())
    stem_counts = Counter(readable_stem(source) for source in titles)
    names = {}
    for source, title in titles.items():
        stem = readable_stem(source)
        if is_readable(source, title, title_counts):
            names[source] = title
        elif stem_counts[stem] == 1:
            names[source] = stem
        else:
            names[source] = f"{stem} ({PurePath(source).parent.name})"
    return names


def display_name(source, names):
    """names may miss a file indexed after they were read."""
    return names.get(source) or readable_stem(source)
