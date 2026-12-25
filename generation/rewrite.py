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
HISTORY_HEADER = "Lịch sử hội thoại (cũ đến mới):"
TURN_SEPARATOR = "\n\n"


class RewriteError(ServiceError):
    """The follow-up question could not be rewritten; retrieval and answering must not run."""


def turn_text(turn):
    return f"Câu hỏi: {turn.question}\nTrả lời: {turn.answer}"


def rewrite_messages(question, history):
    turns = TURN_SEPARATOR.join(turn_text(turn) for turn in history)
    user_content = f"{HISTORY_HEADER}\n{turns}{TURN_SEPARATOR}Câu hỏi tiếp theo: {question}"
    return [
        {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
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


def rewrite_question(question, history, chat):
    selected = select_history(history)
    if not selected:
        return question
    try:
        rewritten = complete(chat, rewrite_messages(question, selected))
    except ServiceError as failure:
        raise RewriteError(str(failure), hint=failure.hint) from failure
    except Exception as failure:
        raise RewriteError(f"Không viết lại được câu hỏi: {failure}") from failure
    rewritten = (rewritten or "").strip()
    if not rewritten:
        raise RewriteError("Câu hỏi viết lại rỗng.")
    return keep_quoted_phrases(question, rewritten)
