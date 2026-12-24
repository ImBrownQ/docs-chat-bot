"""Ask the model to fill the report fields of one document, keeping only values it cites."""
import re

from generation.citations import source_label
from generation.model_call import complete
from generation.report.models import NOT_IN_DOCUMENT, ReportCell

MAX_CONTEXT_CHARS = 10000
LOCAL_CITATION = re.compile(r"\[(\d+)\]")
NOT_FOUND_WORDS = ("không thấy", "không có thông tin", "không đề cập", "không được ghi", "không rõ", "không nêu")
EXTRACT_SYSTEM = (
    "Bạn là trợ lý đọc tài liệu nội bộ. Chỉ dùng các đoạn tài liệu được đưa, không dùng kiến thức bên ngoài. "
    "Với mỗi mục cần điền, trả lời đúng một dòng dạng `Nhãn: giá trị [n]`, trong đó [n] là số của đoạn chứa thông tin. "
    "Bắt buộc ghi [n] ở cuối mỗi dòng có giá trị, ví dụ: `Tiền thuê/tháng: 18.000.000 đồng [3]`; "
    "dòng thiếu [n] sẽ bị bỏ. "
    "Nếu không có thông tin, ghi `Nhãn: Không thấy trong tài liệu`. Không thêm lời dẫn hay giải thích."
)


def has_hint(chunk, fields):
    text = chunk.text.casefold()
    for field in fields:
        for hint in field.hints:
            if hint in text:
                return True
    return False


def context_chunks(chunks, fields, max_chars=MAX_CONTEXT_CHARS):
    """Chunks that mention a field, in reading order; all chunks when none mention one, capped by size."""
    matching = [chunk for chunk in chunks if has_hint(chunk, fields)]
    candidates = matching or list(chunks)
    chosen = []
    size = 0
    for chunk in candidates:
        if chosen and size + len(chunk.text) > max_chars:
            break
        chosen.append(chunk)
        size += len(chunk.text)
    return tuple(chosen)


def extract_messages(chunks, fields):
    blocks = [f"[{number}] ({source_label(chunk)})\n{chunk.text}" for number, chunk in enumerate(chunks, 1)]
    labels = "\n".join(f"- {field.label}" for field in fields)
    user_content = ("Các đoạn tài liệu:\n\n" + "\n\n".join(blocks)
                    + f"\n\nĐiền các mục sau, mỗi mục một dòng, nhớ ghi [n] ở cuối dòng có giá trị:\n{labels}")
    return [{"role": "system", "content": EXTRACT_SYSTEM}, {"role": "user", "content": user_content}]


def field_line(response, label):
    prefix = f"{label}:".casefold()
    for line in response.splitlines():
        stripped = line.strip().lstrip("-*• ").strip()
        if stripped.casefold().startswith(prefix):
            return stripped[len(prefix):]
    return None


def clean_value(text):
    return LOCAL_CITATION.sub("", text).strip(" .;:-")


def is_not_found_value(value):
    folded = value.casefold()
    if not folded:
        return True
    return any(word in folded for word in NOT_FOUND_WORDS)


def valid_citation(line, chunks):
    numbers = [int(number) for number in LOCAL_CITATION.findall(line)]
    for number in numbers:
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
