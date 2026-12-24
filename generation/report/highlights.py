"""Highlights above the comparison table, and the two adjustments the report page offers."""
import re
from dataclasses import replace
from pathlib import Path

from generation.citations import source_label
from generation.model_call import complete
from generation.report.models import ReportHighlight

MAX_HIGHLIGHTS = 4
MAX_PENALTY_CHARS = 8000
BULLET_PREFIX = re.compile(r"^[-*•]\s+")
DOCUMENT_CITATION = re.compile(r"\[(\d+)\]")
PENALTY_HINTS = ("phạt", "chậm thanh toán", "bồi thường", "vi phạm")
HIGHLIGHT_SYSTEM = (
    "Bạn là trợ lý so sánh tài liệu nội bộ. Chỉ dùng bảng số liệu được đưa, không thêm thông tin ngoài. "
    "Nêu 2 đến 4 điểm cần chú ý khi so sánh, mỗi điểm một dòng bắt đầu bằng dấu -, "
    "ghi nguồn bằng [n] theo số tài liệu. "
    "Không thêm số liệu mới ngoài bảng."
)
SHORTEN_SYSTEM = (
    "Bạn là trợ lý so sánh tài liệu nội bộ. Viết lại các điểm cần chú ý cho ngắn hơn, "
    "giữ nguyên số nguồn [n] và không thêm thông tin mới. Mỗi điểm một dòng bắt đầu bằng dấu -."
)
PENALTY_SYSTEM = (
    "Bạn là trợ lý so sánh tài liệu nội bộ. Chỉ dùng các đoạn tài liệu được đưa. "
    "Nêu 1 đến 2 điều khoản phạt hoặc bồi thường do vi phạm, mỗi ý một dòng bắt đầu bằng dấu -, "
    "ghi nguồn bằng [n] theo số tài liệu. Nếu không có, ghi đúng một dòng: - Không thấy điều khoản phạt."
)


def document_label(row):
    return row.title or Path(row.source).name


def table_for_prompt(rows, fields):
    lines = []
    for row in rows:
        cells = []
        for field, cell in zip(fields, row.cells, strict=True):
            shown = cell.value if cell.found else "không có"
            cells.append(f"{field.label}: {shown}")
        lines.append(f"[{row.number}] {document_label(row)} — " + "; ".join(cells))
    return "\n".join(lines)


def compare_messages(rows, fields):
    user_content = (
        "Bảng số liệu đã trích (số [n] là nguồn tài liệu):\n" + table_for_prompt(rows, fields)
        + "\n\nNêu các điểm cần chú ý khi so sánh các tài liệu trên. "
          "Mỗi điểm một dòng bắt đầu bằng dấu -, ghi nguồn bằng [n]."
    )
    return [{"role": "system", "content": HIGHLIGHT_SYSTEM}, {"role": "user", "content": user_content}]


def parse_highlights(text, documents_count, limit=MAX_HIGHLIGHTS):
    highlights = []
    for line in text.splitlines():
        stripped = line.strip()
        if not BULLET_PREFIX.match(stripped):
            continue
        content = BULLET_PREFIX.sub("", stripped).strip()
        if not content:
            continue
        numbers = [int(number) for number in DOCUMENT_CITATION.findall(content)]
        if not numbers or any(not 1 <= number <= documents_count for number in numbers):
            continue
        sources = tuple(dict.fromkeys(numbers))
        highlights.append(ReportHighlight(content, sources))
        if len(highlights) >= limit:
            break
    return tuple(highlights)


def compare_highlights(rows, fields, chat):
    response = complete(chat, compare_messages(rows, fields))
    return parse_highlights(response, len(rows))


def shorten_messages(highlights):
    lines = "\n".join(f"- {highlight.text}" for highlight in highlights)
    user_content = "Các điểm cần chú ý hiện tại:\n" + lines + "\n\nViết lại cho ngắn hơn, giữ nguyên [n]."
    return [{"role": "system", "content": SHORTEN_SYSTEM}, {"role": "user", "content": user_content}]


def shorten_highlights(report, chat):
    if not report.highlights:
        return report
    response = complete(chat, shorten_messages(report.highlights))
    shorter = parse_highlights(response, len(report.rows))
    if not shorter:
        return report
    return replace(report, highlights=shorter)


def penalty_chunks(documents, max_chars=MAX_PENALTY_CHARS):
    blocks = []
    size = 0
    for number, document in enumerate(documents, 1):
        for chunk in document.chunks:
            text = chunk.text.casefold()
            if not any(hint in text for hint in PENALTY_HINTS):
                continue
            block = f"[{number}] ({source_label(chunk)})\n{chunk.text}"
            if blocks and size + len(block) > max_chars:
                return blocks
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
    added = parse_highlights(response, len(report.rows))
    if not added:
        return report
    existing = {highlight.text for highlight in report.highlights}
    merged = list(report.highlights)
    for highlight in added:
        if highlight.text not in existing:
            merged.append(highlight)
            existing.add(highlight.text)
    return replace(report, highlights=tuple(merged))
