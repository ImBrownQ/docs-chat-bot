"""Summarize one whole document from every chunk, keeping the citation numbers the model used."""
from generation.answer import Answer, says_not_found
from generation.citations import cited_chunks, source_label
from generation.model_call import complete
from generation.prompt import NOT_FOUND

SUMMARY_BATCH_CHARS = 6000
CHUNK_SEPARATOR = "\n\n"
NOTE_SEPARATOR = "\n\n"
MAP_SYSTEM_PROMPT = (
    "Bạn là trợ lý tóm tắt tài liệu nội bộ. Chỉ dùng các đoạn tài liệu được đưa, không dùng kiến thức bên ngoài. "
    "Nêu các ý chính, mốc ngày và số tiền có trong đoạn. Mỗi ý phải ghi nguồn bằng số của đoạn, dạng [1] hoặc [2]. "
    "Trả lời bằng tiếng Việt, ngắn gọn, dạng các gạch đầu dòng."
)
REDUCE_SYSTEM_PROMPT = (
    "Bạn là trợ lý tóm tắt tài liệu nội bộ. Chỉ dùng các ý đã trích bên dưới, không thêm thông tin mới. "
    "Viết một bản tóm tắt ngắn gọn bằng tiếng Việt, giữ nguyên số nguồn [n] sau mỗi ý."
)
REDUCE_REASON = "Viết bản tóm tắt từ các ý trên, giữ nguyên số nguồn [n]."


def summary_batches(chunks, max_chars=SUMMARY_BATCH_CHARS):
    """Groups chunks in reading order, keeping each batch under max_chars unless one chunk is longer."""
    limit = max(max_chars, 1)
    batches = []
    current = []
    size = 0
    for chunk in chunks:
        length = len(chunk.text)
        if current and size + length > limit:
            batches.append(current)
            current = []
            size = 0
        current.append(chunk)
        size += length
    if current:
        batches.append(current)
    return batches


def numbered_batches(chunks, max_chars):
    """(global number, chunk) pairs per batch, so [n] still names the same chunk in the final summary."""
    numbered = []
    start = 1
    for batch in summary_batches(chunks, max_chars):
        numbered.append(list(enumerate(batch, start)))
        start += len(batch)
    return numbered


def map_messages(numbered_chunks):
    blocks = [f"[{number}] ({source_label(chunk)})\n{chunk.text}" for number, chunk in numbered_chunks]
    return [
        {"role": "system", "content": MAP_SYSTEM_PROMPT},
        {"role": "user", "content": "Các đoạn tài liệu:\n\n" + CHUNK_SEPARATOR.join(blocks)},
    ]


def reduce_messages(notes):
    return [
        {"role": "system", "content": REDUCE_SYSTEM_PROMPT},
        {"role": "user", "content": "Các ý đã trích:\n\n" + NOTE_SEPARATOR.join(notes) + "\n\n" + REDUCE_REASON},
    ]


def summarize_document(chunks, chat, max_chars=SUMMARY_BATCH_CHARS):
    chunks = tuple(chunks)
    notes = []
    for batch in numbered_batches(chunks, max_chars):
        notes.append(complete(chat, map_messages(batch)))
    notes = [note for note in notes if note]
    if not notes:
        text = NOT_FOUND
    elif len(notes) == 1:
        text = notes[0]
    else:
        text = complete(chat, reduce_messages(notes))
    if says_not_found(text):
        return Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=chunks)
    citations = tuple(cited_chunks(text, chunks))
    return Answer(text=text, citations=citations, cited=bool(citations), not_found=False, chunks=chunks)
