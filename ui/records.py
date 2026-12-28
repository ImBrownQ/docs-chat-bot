"""Merge saved and unsaved exchanges by record id, oldest first."""
from operator import attrgetter


def merge_records(stored, extra):
    merged = list(stored)
    seen = {item.record_id for item in merged}
    for item in extra:
        if item.record_id not in seen:
            merged.append(item)
            seen.add(item.record_id)
    return sorted(merged, key=attrgetter("created_at"))
