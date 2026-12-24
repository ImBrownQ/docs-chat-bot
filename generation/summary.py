"""Summarize one whole document from every chunk, keeping the citation numbers the model used."""
from generation.answer import Answer, says_not_found
from generation.citations import cited_chunks, source_label
from generation.model_call import complete
from generation.prompt import NOT_FOUND

SUMMARY_BATCH_CHARS = 6000
SUMMARY_REDUCE_CHARS = 6000
MAX_REDUCE_ROUNDS = 8
CHUNK_SEPARATOR = "\n\n"
NOTE_SEPARATOR = "\n\n"
REDUCE_PREFIX = "Các ý đã trích:\n\n"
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
        {"role": "user", "content": REDUCE_PREFIX + NOTE_SEPARATOR.join(notes) + "\n\n" + REDUCE_REASON},
    ]


def split_note(note, max_chars):
    """Splits one long note on line boundaries (and hard-splits an over-long line) so a batch stays bounded."""
    if len(note) <= max_chars:
        return [note]
    pieces = []
    current = []
    size = 0
    for line in note.splitlines():
        if len(line) > max_chars:
            if current:
                pieces.append("\n".join(current))
                current = []
                size = 0
            start = 0
            while start < len(line):
                pieces.append(line[start:start + max_chars])
                start += max_chars
            continue
        extra = len(line) + (1 if current else 0)
        if current and size + extra > max_chars:
            pieces.append("\n".join(current))
            current = []
            extra = len(line)
        current.append(line)
        size += extra
    if current:
        pieces.append("\n".join(current))
    return pieces


def note_batches(notes, max_chars):
    """Groups note pieces into batches under max_chars, so no reduce prompt carries all notes at once."""
    pieces = []
    for note in notes:
        pieces.extend(split_note(note, max_chars))
    batches = []
    current = []
    size = 0
    for piece in pieces:
        separator = len(NOTE_SEPARATOR) if current else 0
        if current and size + separator + len(piece) > max_chars:
            batches.append(current)
            current = []
            size = 0
            separator = 0
        current.append(piece)
        size += separator + len(piece)
    if current:
        batches.append(current)
    return batches


def pair_budget(max_chars):
    return max(1, (max_chars - len(NOTE_SEPARATOR)) // 2)


def pair_notes(notes, chat, max_chars):
    """When a round did not make the notes shorter, merge neighbours (inputs kept inside the budget)."""
    budget = pair_budget(max_chars)
    merged = []
    index = 0
    while index < len(notes):
        pair = notes[index:index + 2]
        if len(pair) == 1:
            merged.append(pair[0][:max_chars])
        else:
            clipped = [note[:budget] for note in pair]
            merged.append(complete(chat, reduce_messages(clipped)))
        index += 2
    return merged


def reduce_notes(notes, chat, max_chars=SUMMARY_REDUCE_CHARS):
    current = [note for note in notes if note]
    rounds = 0
    while len(current) > 1 and rounds < MAX_REDUCE_ROUNDS:
        next_notes = []
        for batch in note_batches(current, max_chars):
            next_notes.append(complete(chat, reduce_messages(batch)))
        next_notes = [note for note in next_notes if note]
        if not next_notes:
            return ""
        if len(next_notes) < len(current):
            current = next_notes
        else:
            current = [note for note in pair_notes(current, chat, max_chars) if note]
        rounds += 1
    while len(current) > 1:
        current = [note for note in pair_notes(current, chat, max_chars) if note]
    return current[0] if current else ""


def summarize_document(chunks, chat, max_chars=SUMMARY_BATCH_CHARS, reduce_chars=SUMMARY_REDUCE_CHARS):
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
        text = reduce_notes(notes, chat, reduce_chars)
    if says_not_found(text):
        return Answer(text=NOT_FOUND, citations=(), cited=True, not_found=True, chunks=chunks)
    citations = tuple(cited_chunks(text, chunks))
    return Answer(text=text, citations=citations, cited=bool(citations), not_found=False, chunks=chunks)
