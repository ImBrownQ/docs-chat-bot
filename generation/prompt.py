"""Build the chat messages: fixed rules first (Ollama reuses that cached prefix), then the question, then the
numbered chunks as the result of a search the code already ran. Gemma refuses questions it has the answer to when
the same chunks sit in the user message."""
import json

from generation.citations import source_label
from generation.evidence import compact_tables
from generation.history import select_history

NOT_FOUND = "Không tìm thấy thông tin này trong tài liệu."
SYSTEM_PROMPT = (
    "Bạn là trợ lý hỏi đáp tài liệu nội bộ. Chỉ dùng các đoạn tài liệu được đưa trong tin nhắn, "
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

ANSWER_RULE = (
    "Nêu đủ mọi thông tin trong các đoạn trả lời cho câu hỏi, "
    "giữ nguyên câu chữ, con số và đơn vị như trong đoạn."
)
SEARCH_CALL_ID = "search"
SEARCH_TOOL_NAME = "search_documents"


def numbered_chunk(number, chunk):
    return f"[{number}] ({source_label(chunk)})\n{compact_tables(chunk.text)}"


def history_text(history):
    turns = []
    for turn in history:
        turns.append(f"Câu hỏi trước: {turn.question}\nTrả lời trước: {turn.answer}")
    return HISTORY_HEADER + "\n" + CHUNK_SEPARATOR.join(turns)


def search_call(query):
    """The tool call the model would have made; the code always searches, so the model is called once."""
    arguments = json.dumps({"query": query}, ensure_ascii=False)
    return {
        "id": SEARCH_CALL_ID,
        "type": "function",
        "function": {"name": SEARCH_TOOL_NAME, "arguments": arguments},
    }


def search_result(question, chunks, has_history):
    blocks = []
    if has_history:
        blocks.append(CURRENT_EVIDENCE_RULE)
    for number, chunk in enumerate(chunks, 1):
        blocks.append(numbered_chunk(number, chunk))
    blocks.append(ANSWER_RULE)
    blocks.append(f"Câu hỏi: {question}")
    return CHUNK_SEPARATOR.join(blocks)


def build_messages(question, chunks, history=(), search_query=""):
    """search_query is what the retriever was asked, when it is not the question itself."""
    selected_history = select_history(history)
    user_blocks = []
    if selected_history:
        user_blocks.append(history_text(selected_history))
    user_blocks.append(f"Câu hỏi: {question}")
    result = search_result(question, chunks, has_history=bool(selected_history))
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": CHUNK_SEPARATOR.join(user_blocks)},
        {"role": "assistant", "content": "", "tool_calls": [search_call(search_query or question)]},
        {"role": "tool", "tool_call_id": SEARCH_CALL_ID, "content": result},
    ]
