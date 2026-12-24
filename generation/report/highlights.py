"""Adjustments to the report highlights: shorter wording and penalty clauses from the documents."""
import re
from dataclasses import replace

from generation.citations import cited_numbers, source_label
from generation.model_call import complete
from generation.report.models import ReportHighlight

MAX_PENALTY_PER_DOCUMENT = 4000
BULLET_PREFIX = re.compile(r"^[-*•]\s+")
PENALTY_HINTS = ("phạt", "chậm thanh toán", "bồi thường", "vi phạm")
SHORTEN_SYSTEM = (
    "Bạn là trợ lý so sánh tài liệu nội bộ. Viết lại các điểm cần chú ý cho ngắn hơn, "
    "giữ nguyên số nguồn [n] và không thêm thông tin mới. Mỗi điểm một dòng bắt đầu bằng dấu -."
)
PENALTY_SYSTEM = (
    "Bạn là trợ lý so sánh tài liệu nội bộ. Chỉ dùng các đoạn tài liệu được đưa. "
    "Nêu 1 đến 2 điều khoản phạt hoặc bồi thường do vi phạm, mỗi ý một dòng bắt đầu bằng dấu -, "
    "ghi nguồn bằng [n] theo số tài liệu. Nếu không có, ghi đúng một dòng: - Không thấy điều khoản phạt."
)


def parse_highlights(text, documents_count, limit):
    highlights = []
    for line in text.splitlines():
        stripped = line.strip()
        if not BULLET_PREFIX.match(stripped):
            continue
        content = BULLET_PREFIX.sub("", stripped).strip()
        if not content:
            continue
        numbers = cited_numbers(content)
        if not numbers or any(not 1 <= number <= documents_count for number in numbers):
            continue
        highlights.append(ReportHighlight(content, tuple(numbers)))
        if limit is not None and len(highlights) >= limit:
            break
    return tuple(highlights)


def shorten_messages(highlights):
    lines = "\n".join(f"- {highlight.text}" for highlight in highlights)
    user_content = "Các điểm cần chú ý hiện tại:\n" + lines + "\n\nViết lại cho ngắn hơn, giữ nguyên [n]."
    return [{"role": "system", "content": SHORTEN_SYSTEM}, {"role": "user", "content": user_content}]


def shorten_highlights(report, chat):
    if not report.highlights:
        return report
    sourced = [highlight for highlight in report.highlights if highlight.sources]
    if not sourced:
        return report
    response = complete(chat, shorten_messages(sourced))
    shorter = parse_highlights(response, len(report.rows), limit=len(sourced))
    if not shorter:
        return report
    replacements = iter(shorter)
    merged = []
    for highlight in report.highlights:
        if not highlight.sources:
            merged.append(highlight)
            continue
        replacement = next(replacements, None)
        if replacement is not None:
            merged.append(replacement)
    return replace(report, highlights=tuple(merged))


def penalty_chunks(documents):
    """Penalty clauses of every document, each document getting its own character budget."""
    blocks = []
    for number, document in enumerate(documents, 1):
        size = 0
        for chunk in document.chunks:
            text = chunk.text.casefold()
            if not any(hint in text for hint in PENALTY_HINTS):
                continue
            block = f"[{number}] ({source_label(chunk)})\n{chunk.text}"
            if size and size + len(block) > MAX_PENALTY_PER_DOCUMENT:
                break
            blocks.append(block)
            size += len(block)
    return blocks


def penalty_messages(blocks):
    user_content = (
        "Các đoạn tài liệu (số [n] là nguồn tài liệu):\n\n" + "\n\n".join(blocks)
        + "\n\nNêu các điều khoản phạt hoặc bồi thường do vi phạm. Mỗi ý một dòng bắt đầu bằng dấu -, ghi nguồn [n]."
    )
    return [{"role": "system", "content": PENALTY_SYSTEM}, {"role": "user", "content": user_content}]


def add_penalty_points(report, documents, chat):
    blocks = penalty_chunks(documents)
    if not blocks:
        return report
    response = complete(chat, penalty_messages(blocks))
    added = parse_highlights(response, len(report.rows), limit=None)
    if not added:
        return report
    existing = {highlight.text for highlight in report.highlights}
    merged = list(report.highlights)
    for highlight in added:
        if highlight.text not in existing:
            merged.append(highlight)
            existing.add(highlight.text)
    return replace(report, highlights=tuple(merged))
