"""Build the chat messages: fixed rules first (Ollama reuses that cached prefix), numbered chunks, the question last."""
from generation.citations import source_label

NOT_FOUND = "Không tìm thấy thông tin này trong tài liệu."
SYSTEM_PROMPT = (
    "Bạn là trợ lý hỏi đáp tài liệu nội bộ. Chỉ dùng các đoạn tài liệu được đưa trong tin nhắn, "
    "không dùng kiến thức bên ngoài. Mỗi ý trong câu trả lời phải ghi nguồn bằng số của đoạn, dạng [1] hoặc [2]. "
    f"Nếu các đoạn không có thông tin để trả lời, chỉ trả lời đúng một câu: {NOT_FOUND} "
    "Trả lời bằng tiếng Việt, ngắn gọn."
)
CHUNK_SEPARATOR = "\n\n"


def numbered_chunk(number, chunk):
    return f"[{number}] ({source_label(chunk)})\n{chunk.text}"


def build_messages(question, chunks):
    blocks = []
    for number, chunk in enumerate(chunks, 1):
        blocks.append(numbered_chunk(number, chunk))
    blocks.append(f"Câu hỏi: {question}")
    user_content = CHUNK_SEPARATOR.join(blocks)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
