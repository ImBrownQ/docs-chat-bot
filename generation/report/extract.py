"""Ask the model to fill the report fields of one document, keeping only values it cites."""
import re

from generation.citations import CITATION_PATTERN, cited_numbers, source_label
from generation.model_call import complete
from generation.report.models import NOT_IN_DOCUMENT, ReportCell

MAX_CONTEXT_CHARS = 10000
MAX_FIELD_CHARS = 3000
NOT_FOUND_START = re.compile(
    r"^(?:không|chưa)\s+(?:thấy|tìm thấy|đề cập|được ghi|ghi|nêu|rõ|nhắc đến|có thông tin|thông tin)\b",
    re.IGNORECASE,
)
CONTRAST_WORD = re.compile(r"\b(?:nhưng|tuy nhiên|song|và|hoặc)\b|[,;]", re.IGNORECASE)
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
    """Chunks that mention the field, in reading order, within this field's budget."""
    chosen = []
    size = 0
    for chunk in chunks:
        if not has_hint(chunk, field):
            continue
        length = len(chunk.text)
        if length > max_chars - size:
            continue
        chosen.append(chunk)
        size += length
    return chosen


def fallback_chunks(chunks, max_chars):
    chosen = []
    size = 0
    for chunk in chunks:
        length = len(chunk.text)
        if length > max_chars - size:
            continue
        chosen.append(chunk)
        size += length
    return tuple(chosen)


def context_chunks(chunks, fields, max_field_chars=MAX_FIELD_CHARS, max_chars=MAX_CONTEXT_CHARS):
    """Chunks that mention any field, reserving a per-field budget inside the total max_chars limit."""
    all_chunks = list(chunks)
    fields = tuple(fields)
    if not fields or max_chars <= 0:
        return ()
    field_budget = min(max_field_chars, max_chars // len(fields))
    selected = set()
    for field in fields:
        for chunk in field_chunks(all_chunks, field, field_budget):
            selected.add(chunk.chunk_id)
    if selected:
        return tuple(chunk for chunk in all_chunks if chunk.chunk_id in selected)
    return fallback_chunks(all_chunks, max_chars)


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
    """True only when the whole value is a short negative statement, not a clause with real information."""
    stripped = value.strip()
    if not NOT_FOUND_START.match(stripped):
        return False
    return CONTRAST_WORD.search(stripped) is None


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
    if not value or is_not_found_value(value):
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
