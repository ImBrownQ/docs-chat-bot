"""Build the chat messages and the tool result: fixed rules first (Ollama reuses that cached prefix)."""
from generation.citations import source_label
from generation.history import select_history

NOT_FOUND = "Không tìm thấy thông tin này trong tài liệu."
SYSTEM_PROMPT = (
    "Bạn là trợ lý hỏi đáp tài liệu nội bộ. Nếu tin nhắn chỉ là chào hỏi, cảm ơn hoặc hỏi về chính bạn, "
    "hãy trả lời ngắn gọn, không gọi công cụ. Mọi câu hỏi khác đều phải gọi search_documents trước khi trả lời, "
    "kể cả khi bạn nghĩ tài liệu không có. Chỉ dùng các đoạn tài liệu do search_documents trả về, "
    "không dùng kiến thức bên ngoài. Mỗi ý trong câu trả lời phải ghi nguồn bằng số của đoạn, dạng [1] hoặc [2]. "
    "Nếu các đoạn có thông tin liên quan đến câu hỏi, hãy trả lời bằng thông tin đó dù chưa chắc đủ. "
    f"Chỉ khi không đoạn nào liên quan đến câu hỏi, trả lời đúng một câu: {NOT_FOUND} "
    "Trả lời bằng tiếng Việt, ngắn gọn."
)
CHUNK_SEPARATOR = "\n\n"
HISTORY_HEADER = "Ngữ cảnh hội thoại (chỉ để hiểu câu hỏi tiếp theo, không phải nguồn trích dẫn):"
CURRENT_EVIDENCE_RULE = (
    "Chỉ các đoạn tài liệu [n] bên dưới là bằng chứng trả lời. "
    "Số [n] chỉ tham chiếu các đoạn tài liệu bên dưới; "
    "không dùng lại số [n] trong câu trả lời cũ làm nguồn."
)

FAITHFUL_WORDING_RULE = (
    "Khi nêu thông tin từ các đoạn, giữ nguyên câu chữ, con số và đơn vị như trong đoạn; "
    "không diễn đạt lại, không quy đổi."
)


def numbered_chunk(number, chunk):
    return f"[{number}] ({source_label(chunk)})\n{chunk.text}"


def history_text(history):
    turns = []
    for turn in history:
        turns.append(f"Câu hỏi trước: {turn.question}\nTrả lời trước: {turn.answer}")
    return HISTORY_HEADER + "\n" + CHUNK_SEPARATOR.join(turns)


def build_messages(question, history=()):
    selected_history = select_history(history)
    blocks = []
    if selected_history:
        blocks.append(history_text(selected_history))
    blocks.append(f"Câu hỏi: {question}")
    user_content = CHUNK_SEPARATOR.join(blocks)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_tool_result(question, chunks, history=()):
    selected_history = select_history(history)
    blocks = []
    if selected_history:
        blocks.append(CURRENT_EVIDENCE_RULE)
    for number, chunk in enumerate(chunks, 1):
        blocks.append(numbered_chunk(number, chunk))
    blocks.append(FAITHFUL_WORDING_RULE)
    blocks.append(f"Câu hỏi: {question}")
    return CHUNK_SEPARATOR.join(blocks)
