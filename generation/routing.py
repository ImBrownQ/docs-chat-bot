"""Classify a message as small talk before deciding whether to search documents."""
from generation.model_call import complete

ROUTE_SYSTEM_PROMPT = (
    "Bạn phân loại tin nhắn gửi tới trợ lý hỏi đáp tài liệu nội bộ. Chỉ trả về đúng một từ:\n"
    "CHAT: cả tin nhắn chỉ là chào hỏi, cảm ơn, tạm biệt, xã giao, hoặc hỏi về chính trợ lý "
    "(là ai, làm được gì, dùng thế nào).\n"
    "SEARCH: mọi tin nhắn khác. Tin nhắn có lời chào hoặc cảm ơn kèm một câu hỏi khác luôn là SEARCH. "
    "Khi không chắc, chọn SEARCH.\n"
    "Ví dụ:\n"
    '"chào bạn" → CHAT\n'
    '"bạn làm được gì?" → CHAT\n'
    '"cảm ơn, còn phí gửi xe?" → SEARCH\n'
    '"sau đó thì sao?" → SEARCH'
)
SMALL_TALK_LABEL = "CHAT"
SMALL_TALK_SYSTEM_PROMPT = (
    "Bạn là trợ lý hỏi đáp tài liệu nội bộ. Người dùng đang chào hỏi, xã giao hoặc hỏi về chính bạn.\n"
    "Trả lời bằng tiếng Việt, 1-2 câu, thân thiện.\n"
    "Việc bạn làm được: trả lời câu hỏi từ tài liệu đã nạp kèm nguồn, và tóm tắt một tài liệu. "
    "Không nhận làm việc nào khác.\n"
    "Không nêu nội dung cụ thể của tài liệu. Nếu được hỏi bạn là model nào, nói rằng bạn không có thông tin đó."
)


def route_messages(question):
    return [
        {"role": "system", "content": ROUTE_SYSTEM_PROMPT},
        {"role": "user", "content": f"Tin nhắn: {question}"},
    ]


def is_small_talk(question, chat):
    reply = complete(chat, route_messages(question))
    return reply.strip() == SMALL_TALK_LABEL


def small_talk_messages(question):
    return [
        {"role": "system", "content": SMALL_TALK_SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]


def small_talk_reply(question, chat):
    return complete(chat, small_talk_messages(question))
