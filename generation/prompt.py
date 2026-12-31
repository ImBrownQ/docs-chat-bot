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
CHALLENGE_ANSWER_RULE = (
    "Người dùng đang phản ứng với một câu trả lời trước trong lịch sử. Hãy đối chiếu câu trả lời trước đó với các "
    "đoạn tài liệu ở trên rồi đáp thẳng điều họ vặn hỏi: nếu câu trả lời trước sai hoặc thiếu so với các đoạn thì nhận "
    "sai ngắn gọn, nói rõ câu trả lời trước sai hoặc thiếu ở điểm nào, và nêu thông tin đúng theo đoạn; riêng trường "
    "hợp câu trả lời trước báo không tìm thấy trong khi các đoạn có thông tin, nói rõ lần trước báo không tìm thấy "
    "là sai và nêu thông tin đúng; nếu câu trả lời trước đúng thì giữ nguyên dữ kiện, nói rõ đoạn nào ghi như vậy và "
    "không đổi theo lời người dùng; chỉ nói câu trả lời trước sai hoặc thiếu khi câu trả lời trước mâu thuẫn với "
    "đoạn hoặc bỏ sót đúng dữ kiện người dùng đang hỏi lại; nếu câu trả lời trước đã đúng ở dữ kiện được hỏi lại thì "
    "khẳng định là đúng, không coi việc đoạn có thêm chi tiết khác là câu trả lời trước sai; khi câu trả lời trước "
    "có nhiều dữ kiện được hỏi lại, nêu đủ các dữ kiện đó theo đoạn. Khi nói một câu trả lời trước sai, nêu lại chính "
    "giá trị sai của câu đó; nếu các câu trả lời trước khác nhau, đối chiếu từng câu với đoạn rồi nêu giá trị nào "
    "đúng, giá trị nào sai. Khi người dùng hỏi nguồn hoặc cần trích dẫn, nêu tên tài liệu và mục, "
    "không chỉ [n]. Không đoán lý do kỹ thuật vì sao lần trước trả lời khác. Không đáp lại lời xúc phạm."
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
    """The tool call the model would have made; the code runs the search, so answering takes one call."""
    arguments = json.dumps({"query": query}, ensure_ascii=False)
    return {
        "id": SEARCH_CALL_ID,
        "type": "function",
        "function": {"name": SEARCH_TOOL_NAME, "arguments": arguments},
    }


def search_result(question, chunks, has_history, is_challenge=False):
    blocks = []
    if has_history:
        blocks.append(CURRENT_EVIDENCE_RULE)
    for number, chunk in enumerate(chunks, 1):
        blocks.append(numbered_chunk(number, chunk))
    blocks.append(ANSWER_RULE)
    if has_history and is_challenge:
        blocks.append(CHALLENGE_ANSWER_RULE)
    blocks.append(f"Câu hỏi: {question}")
    return CHUNK_SEPARATOR.join(blocks)


def build_messages(question, chunks, history=(), search_query="", is_challenge=False, repeated_question=""):
    """search_query is what the retriever was asked, when it is not the question itself.
    repeated_question is the old question the user asks again, when the message only points at it."""
    selected_history = select_history(history)
    question_to_answer = repeated_question or question
    asked = question if is_challenge else question_to_answer    # a challenge also needs a reply to its complaint
    user_blocks = []
    if selected_history:
        user_blocks.append(history_text(selected_history))
    user_blocks.append(f"Câu hỏi: {asked}")
    result = search_result(
        question_to_answer, chunks, has_history=bool(selected_history), is_challenge=is_challenge)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": CHUNK_SEPARATOR.join(user_blocks)},
        {"role": "assistant", "content": "", "tool_calls": [search_call(search_query or question)]},
        {"role": "tool", "tool_call_id": SEARCH_CALL_ID, "content": result},
    ]
