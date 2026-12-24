"""Ask the model to fill the report fields of one document, keeping only values it cites."""
import re

from generation.citations import CITATION_PATTERN, cited_numbers, source_label
from generation.model_call import complete
from generation.report.models import NOT_IN_DOCUMENT, ReportCell

MAX_CONTEXT_CHARS = 10000
MAX_FIELD_CHARS = 3000
NEGATIVE_START = re.compile(r"^(?:không|chưa)\b", re.IGNORECASE)
MARKDOWN_MARKS = r"[*_`]{0,3}"
EXTRACT_SYSTEM = (
    "Bạn là trợ lý đọc tài liệu nội bộ. Chỉ dùng các đoạn tài liệu được đưa, không dùng kiến thức bên ngoài. "
    "Với mỗi mục cần điền, trả lời đúng một dòng dạng `Nhãn: giá trị [n]`, trong đó [n] là số của đoạn chứa thông tin. "
    "Bắt buộc ghi [n] ở cuối mỗi dòng có giá trị, ví dụ: `Tiền thuê/tháng: 18.000.000 đồng [3]`; "
    "dòng thiếu [n] sẽ bị bỏ. "
    "Nếu không có thông tin, ghi `Nhãn: Không thấy trong tài liệu`. Không thêm lời dẫn hay giải thích."
)


def has_hint(chunk, field):
    text = chunk.text.casefold()
    return any(hint in text for hint in field.hints)


def field_chunks(chunks, field, max_chars):
    """Chunks that mention the field, in reading order, up to this field's own budget."""
    chosen = []
    size = 0
    for chunk in chunks:
        if not has_hint(chunk, field):
            continue
        if chosen and size + len(chunk.text) > max_chars:
            break
        chosen.append(chunk)
        size += len(chunk.text)
    return chosen


def context_chunks(chunks, fields, max_field_chars=MAX_FIELD_CHARS, max_chars=MAX_CONTEXT_CHARS):
    """Chunks that mention any field, reserving a budget for each field so a late clause is not cut off."""
    all_chunks = list(chunks)
    selected = set()
    for field in fields:
        for chunk in field_chunks(all_chunks, field, max_field_chars):
            selected.add(chunk.chunk_id)
    if selected:
        return tuple(chunk for chunk in all_chunks if chunk.chunk_id in selected)
    chosen = []
    size = 0
    for chunk in all_chunks:
        if chosen and size + len(chunk.text) > max_chars:
            break
        chosen.append(chunk)
        size += len(chunk.text)
    return tuple(chosen)


def extract_messages(chunks, fields):
    blocks = [f"[{number}] ({source_label(chunk)})\n{chunk.text}" for number, chunk in enumerate(chunks, 1)]
    labels = "\n".join(f"- {field.label}: {field.ask or field.label}" for field in fields)
    user_content = ("Các đoạn tài liệu:\n\n" + "\n\n".join(blocks)
                    + f"\n\nĐiền các mục sau, mỗi mục một dòng, nhớ ghi [n] ở cuối dòng có giá trị:\n{labels}")
    return [{"role": "system", "content": EXTRACT_SYSTEM}, {"role": "user", "content": user_content}]


def label_pattern(label):
    return re.compile(
        r"^\s*(?:[-*•]|\d+[.)])?\s*" + MARKDOWN_MARKS + r"\s*" + re.escape(label) + r"\s*"
        + r"(?:" + MARKDOWN_MARKS + r"\s*[:：]\s*|[:：]\s*" + MARKDOWN_MARKS + r"\s*)" + MARKDOWN_MARKS
        + r"\s*(.*)$",
        re.IGNORECASE,
    )


def field_line(response, label):
    pattern = label_pattern(label)
    for line in response.splitlines():
        match = pattern.match(line.strip())
        if match is not None:
            return match.group(1)
    return None


def clean_value(text):
    without_citations = CITATION_PATTERN.sub("", text)
    return without_citations.strip(" \t*_`.;:-")


def is_not_found_value(value):
    """True only when the whole value is a negative statement, not when a word inside it is negative."""
    return bool(NEGATIVE_START.match(value.strip()))


def valid_citation(line, chunks):
    for number in cited_numbers(line):
        if 1 <= number <= len(chunks):
            return chunks[number - 1]
    return None


def parse_cell(response, field, chunks):
    line = field_line(response, field.label)
    if line is None:
        return ReportCell(NOT_IN_DOCUMENT)
    value = clean_value(line)
    if is_not_found_value(value):
        return ReportCell(NOT_IN_DOCUMENT)
    chunk = valid_citation(line, chunks)
    if chunk is None:
        return ReportCell(NOT_IN_DOCUMENT)
    return ReportCell(value=value, pages=tuple(chunk.pages), found=True)


def extract_cells(chunks, fields, chat):
    """One ReportCell per field; a document without chunks is skipped without calling the model."""
    context = context_chunks(chunks, fields)
    if not context:
        return tuple(ReportCell(NOT_IN_DOCUMENT) for _field in fields)
    response = complete(chat, extract_messages(context, fields))
    return tuple(parse_cell(response, field, context) for field in fields)
