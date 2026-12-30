"""Rewrite a follow-up question into a standalone question before retrieval."""
from generation.history import select_history
from generation.model_call import complete
from ingestion.errors import ServiceError
from retrieval.document_filter import quoted_phrases

REWRITE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi tiếp theo của người dùng thành một câu hỏi độc lập, rõ chủ thể và tài liệu, "
    "dựa trên lịch sử hội thoại. Chỉ dùng thông tin có trong lịch sử và câu hỏi; "
    "không bịa thêm tên tài liệu hoặc dữ kiện. Không trả lời câu hỏi. "
    "Giữ nguyên văn mọi cụm trong ngoặc kép của câu hỏi, kể cả dấu ngoặc. "
    "Chỉ trả về đúng câu hỏi đã viết lại, không giải thích, không đánh số."
)
CHALLENGE_REWRITE_RULE = (
    "Câu viết lại dùng để tìm trong tài liệu: bỏ phần thái độ, phần nói về chính chatbot và các số nguồn dạng [n]. "
    "Nếu người dùng vặn hỏi, nghi ngờ hoặc phản đối câu trả lời trước, viết thành câu hỏi về đúng dữ kiện đang bị "
    "tranh cãi và giữ rõ đối tượng, chủ thể mà dữ kiện đó nói tới theo lịch sử; không dùng con số hay khẳng định của "
    "người dùng làm sự thật. "
    "Nếu câu trả lời trước báo không tìm thấy, câu viết lại phải hỏi tài liệu có quy định hoặc thông tin về chủ đề "
    "đó không và nội dung cụ thể là gì. "
    "Nếu người dùng nói câu trả lời trước khác đi hoặc mâu thuẫn mà không nêu rõ dữ kiện nào, giữ lại các dữ kiện "
    "chính trong câu trả lời trước và hỏi tài liệu ghi gì về chúng. "
    "Nếu tin nhắn hỏi nhiều ý, giữ đủ các ý."
)
HISTORY_HEADER = "Lịch sử hội thoại (cũ đến mới):"
TURN_SEPARATOR = "\n\n"


class RewriteError(ServiceError):
    """The follow-up question could not be rewritten; retrieval and answering must not run."""


def turn_text(turn):
    return f"Câu hỏi: {turn.question}\nTrả lời: {turn.answer}"


def rewrite_messages(question, history, is_challenge=False):
    turns = TURN_SEPARATOR.join(turn_text(turn) for turn in history)
    user_content = f"{HISTORY_HEADER}\n{turns}{TURN_SEPARATOR}Câu hỏi tiếp theo: {question}"
    system_prompt = REWRITE_SYSTEM_PROMPT
    if is_challenge:
        system_prompt = f"{REWRITE_SYSTEM_PROMPT} {CHALLENGE_REWRITE_RULE}"
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]


def keep_quoted_phrases(question, rewritten):
    """Retrieval filters by the quoted document name, so a phrase the model dropped is put back."""
    kept = quoted_phrases(rewritten)
    missing = []
    for phrase in quoted_phrases(question):
        if phrase not in kept and phrase not in missing:
            missing.append(phrase)
    for phrase in missing:
        rewritten = f"{rewritten} “{phrase}”"
    return rewritten


def rewrite_question(question, history, chat, is_challenge=False):
    selected = select_history(history)
    if not selected:
        return question
    try:
        rewritten = complete(chat, rewrite_messages(question, selected, is_challenge=is_challenge))
    except ServiceError as failure:
        raise RewriteError(str(failure), hint=failure.hint) from failure
    except Exception as failure:
        raise RewriteError(f"Không viết lại được câu hỏi: {failure}") from failure
    rewritten = (rewritten or "").strip()
    if not rewritten:
        raise RewriteError("Câu hỏi viết lại rỗng.")
    return keep_quoted_phrases(question, rewritten)
