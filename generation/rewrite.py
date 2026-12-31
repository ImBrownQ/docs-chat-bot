"""Rewrite a follow-up question into a standalone question before retrieval."""
import re
import unicodedata

from generation.history import select_history
from generation.model_call import complete
from generation.prompt import NOT_FOUND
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
    "Nếu câu hỏi cần trả lời là câu cũ đã bị báo không tìm thấy, câu viết lại phải hỏi tài liệu có quy định hoặc "
    "thông tin về chủ đề đó không và nội dung cụ thể là gì. "
    "Nếu người dùng nói câu trả lời trước khác đi hoặc mâu thuẫn mà không nêu rõ dữ kiện nào, giữ lại các dữ kiện "
    "chính trong câu trả lời trước và hỏi tài liệu ghi gì về chúng. "
    "Nếu tin nhắn hỏi nhiều ý, giữ đủ các ý."
)
REWRITTEN_LABEL = "Câu hỏi viết lại:"
# The model names the complaint and the question first; asked for the question alone it takes the latest topic.
TURN_CHOICE_RULE = (
    "Riêng lượt này trả về đúng bốn dòng, mỗi dòng mở đầu bằng nhãn: "
    "\"Họ chê câu trả lời cũ:\" chọn một trong ba theo lời họ nói trong tin nhắn: sai hoặc mâu thuẫn, báo không tìm "
    "thấy (chỉ khi lời họ có ý là chatbot đã nói không có thông tin, dù diễn đạt bằng cách nào), không nói rõ; "
    "\"Câu hỏi mới:\" phần tin nhắn hỏi về một đối tượng mà chính tin nhắn nêu, viết lại có dấu, thêm đối tượng còn "
    "thiếu theo lượt mới nhất; lời đòi trả lời lại hay xem lại không phải câu hỏi mới, khi đó ghi \"không có\"; "
    "\"Câu hỏi cũ bị chê:\" ghi \"không có\" nếu đã có câu hỏi mới; nếu họ chê báo không tìm thấy thì chép đủ các câu "
    "đã bị báo không tìm thấy mà họ nhắc tới; nếu họ tả câu trả lời của một lượt khác thì chép câu hỏi của lượt đó; "
    "còn lại chép câu hỏi mới nhất; "
    f"\"{REWRITTEN_LABEL}\" câu hỏi độc lập viết từ hai dòng trên, giữ câu hỏi mới nếu có, luôn ở dạng câu hỏi."
)
# Labels as the model may write them: any case, list marks, bold or quotes, a space before the colon.
FINAL_LINE = re.compile(r"[\W\d_]*câu hỏi viết lại[\s*_\"”]*:(?:[*_\"”]+(?=\s|$))?(.*)", re.IGNORECASE)
WORKING_LINE = re.compile(
    r"[\W\d_]*(?:họ chê câu trả lời cũ|câu hỏi mới|câu hỏi cũ bị chê)[\s*_\"”]*:", re.IGNORECASE)
QUOTED_LINE = re.compile(r"[\"“]([^\"“”]+)[\"”]")
MARKUP = " *_`"
NO_QUESTION = "không có"
HISTORY_HEADER = "Lịch sử hội thoại (cũ đến mới):"
LATEST_QUESTION_HEADER = "Câu hỏi mới nhất:"
NOT_FOUND_HEADER = "Các câu hỏi đã bị báo không tìm thấy:"
TURN_SEPARATOR = "\n\n"


class RewriteError(ServiceError):
    """The follow-up question could not be rewritten; retrieval and answering must not run."""


def turn_text(turn):
    return f"Câu hỏi: {turn.question}\nTrả lời: {turn.answer}"


def turn_choices(history):
    """The latest question, then the questions answered with NOT_FOUND, for a challenge that may be about either.
    Empty when there is nothing to choose: a single turn, or no such answer."""
    not_found_lines = [f"- {turn.question}" for turn in history if turn.answer == NOT_FOUND]
    if len(history) < 2 or not not_found_lines:
        return ""
    latest_block = f"{LATEST_QUESTION_HEADER}\n- {history[-1].question}"
    not_found_block = "\n".join([NOT_FOUND_HEADER, *not_found_lines])
    return f"{latest_block}{TURN_SEPARATOR}{not_found_block}"


def rewrite_messages(question, history, is_challenge=False):
    turns = TURN_SEPARATOR.join(turn_text(turn) for turn in history)
    system_prompt = REWRITE_SYSTEM_PROMPT
    if is_challenge:
        system_prompt = f"{REWRITE_SYSTEM_PROMPT} {CHALLENGE_REWRITE_RULE}"
        choices = turn_choices(history)
        if choices:
            system_prompt = f"{system_prompt} {TURN_CHOICE_RULE}"
            turns = f"{turns}{TURN_SEPARATOR}{choices}"
    user_content = f"{HISTORY_HEADER}\n{turns}{TURN_SEPARATOR}Câu hỏi tiếp theo: {question}"
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]


def final_question(reply):
    """The question in a reply to TURN_CHOICE_RULE; empty when there is none, so working lines are never searched."""
    normalized = unicodedata.normalize("NFC", reply)
    lines = [line.strip() for line in normalized.splitlines() if line.strip()]
    for position, line in enumerate(lines):
        label = FINAL_LINE.match(line)
        if label is None:
            continue
        following = lines[position + 1:position + 2]
        question = label.group(1).strip(MARKUP) or "".join(following).strip(MARKUP)
        quoted = QUOTED_LINE.fullmatch(question)
        if quoted:
            question = quoted.group(1)
        is_unusable = WORKING_LINE.match(question) or question.casefold().rstrip(".") == NO_QUESTION
        return "" if is_unusable else question
    if not lines or WORKING_LINE.match(lines[-1]):
        return ""
    is_bare_question = len(lines) == 1 or lines[-1].endswith("?")
    return lines[-1] if is_bare_question else ""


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
    if is_challenge and turn_choices(selected):
        rewritten = final_question(rewritten)
    if not rewritten:
        raise RewriteError("Câu hỏi viết lại rỗng.")
    return keep_quoted_phrases(question, rewritten)
