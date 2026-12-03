from collections import Counter


def coverage_table(questions, results):
    """Lines of 'requires / kind: hits/total' for the measured questions."""
    totals = Counter()
    hits = Counter()
    for question in questions:
        if question.id not in results:
            continue
        group = (question.requires, question.kind)
        totals[group] += 1
        if results[question.id]:
            hits[group] += 1

    lines = []
    for group in sorted(totals):
        requires, kind = group
        lines.append(f"{requires:5} {kind:14} {hits[group]:3}/{totals[group]}")
    return lines
