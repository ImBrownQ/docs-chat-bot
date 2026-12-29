"""Classify what a message does in the conversation, and answer small talk without searching."""
from generation.history import clip_turn
from generation.model_call import complete

ROUTE_SYSTEM_PROMPT = (
    "Một tin nhắn có thể làm nhiều việc cùng lúc. Liệt kê MỌI việc người dùng làm trong tin nhắn mới nhất gửi "
    "trợ lý hỏi đáp tài liệu nội bộ, xét trong hội thoại:\n"
    "REACT: bày tỏ thái độ hoặc cảm xúc về câu trả lời hay về trợ lý: khen, chê, mỉa mai, giận, ngạc nhiên, "
    "mất tin tưởng, phàn nàn chung chung về câu trả lời hoặc việc hỏi đáp mà không nêu chủ đề, dữ kiện nào cần tra; "
    "kể cả chê sai hoặc hỏi vặn mà không nói rõ sai ở đâu.\n"
    "SOCIAL: chào hỏi, cảm ơn, tạm biệt, hoặc hỏi về chính trợ lý: là ai, giúp được gì, cách dùng trợ lý.\n"
    "ASK: hỏi về nội dung tài liệu, nêu một chủ đề (kể cả một cụm danh từ đứng một mình), đưa ra một chi tiết "
    "cụ thể khác với câu trả lời, nhắc lại chủ đề hoặc điều người dùng đã hỏi kể cả trong lời chê trách, "
    "nhờ trợ lý giúp kể cả khi chưa nói rõ việc gì, hoặc yêu cầu trợ lý làm tiếp, làm lại, kiểm tra lại. "
    "Câu hỏi yêu cầu xác nhận hay kiểm chứng thông tin là ASK; câu cảm thán ngạc nhiên hay mất tin tưởng là REACT. "
    "Hỏi về chính trợ lý không phải là ASK.\n"
    "Tin nhắn vừa bày tỏ thái độ vừa nêu nội dung cần tra thì có cả REACT và ASK. "
    "Mọi tin nhắn phải có ít nhất một nhãn; nếu không rõ là REACT hay SOCIAL thì liệt kê ASK.\n"
    "Chỉ trả về các nhãn có trong tin nhắn, cách nhau bằng dấu phẩy, không giải thích."
)
SMALL_TALK_LABEL = "CHAT"
SMALL_TALK_SYSTEM_PROMPT = (
    "Bạn là trợ lý hỏi đáp tài liệu nội bộ. Tin nhắn mới nhất của người dùng không hỏi gì về tài liệu: "
    "họ đang xã giao, hỏi về chính bạn, hoặc phản ứng với câu trả lời trước. Đáp lại đúng điều họ vừa nói, "
    "bằng tiếng Việt, 1-2 câu, tự nhiên, không chào lại giữa hội thoại.\n"
    "Không xin lỗi và không nhắc đến góp ý hay việc cải thiện.\n"
    "Việc bạn làm được: trả lời câu hỏi từ tài liệu đã nạp kèm nguồn, và tóm tắt một tài liệu. "
    "Không nhận làm việc nào khác. Không nêu nội dung cụ thể của tài liệu. Nếu được hỏi bạn là model nào, "
    "nói rằng bạn không có thông tin đó."
)
ATTITUDE_SYSTEM_PROMPT = (
    "Người dùng vừa gửi một tin nhắn cho trợ lý hỏi đáp tài liệu. Xác định thái độ thể hiện trong chính tin nhắn "
    "mới nhất; lượt trước chỉ để hiểu ngữ cảnh, câu trả lời trước không tìm thấy thông tin "
    "không có nghĩa là họ đang chê.\n"
    "NEGATIVE: không hài lòng: chê, chửi, mỉa mai, giận, thất vọng, nói câu trả lời sai, kém hoặc khó hiểu.\n"
    "POSITIVE: hài lòng: khen, kể cả khen bằng tiếng lóng, cảm ơn, đồng ý, đã hiểu.\n"
    "QUESTION: hỏi về chính trợ lý: là ai, làm được gì, dùng thế nào.\n"
    "NEUTRAL: chào hỏi, tạm biệt, đùa vui hoặc không rõ thái độ.\n"
    "Chỉ trả về đúng một từ: NEGATIVE, POSITIVE, QUESTION hoặc NEUTRAL."
)
NEGATIVE_LABEL = "NEGATIVE"
NEGATIVE_REPLY = (
    "Xin lỗi vì câu trả lời chưa làm bạn hài lòng. Tôi sẽ ghi nhận góp ý này để tối ưu cho những lần sau."
)
ACTION_LABELS = frozenset({"REACT", "SOCIAL", "ASK"})
SMALL_TALK_ACTIONS = frozenset({"REACT", "SOCIAL"})
ROUTING_HISTORY_CHARS = 600


def parse_actions(reply):
    """The action labels in a comma-separated reply; empty when empty, unknown or with extra text."""
    if not reply or not reply.strip():
        return frozenset()
    actions = set()
    for part in reply.split(","):
        label = part.strip()
        if label not in ACTION_LABELS:
            return frozenset()
        actions.add(label)
    return frozenset(actions)


def previous_turn(history):
    turns = tuple(history or ())
    if not turns:
        return None
    return clip_turn(turns[-1], ROUTING_HISTORY_CHARS)


def with_context(question, previous):
    if previous is None:
        return f"Tin nhắn mới nhất: {question}"
    return (f"Lượt trước\nNgười dùng: {previous.question}\n"
            f"Trợ lý: {previous.answer}\n\nTin nhắn mới nhất: {question}")


def route_messages(question, previous=None):
    return [
        {"role": "system", "content": ROUTE_SYSTEM_PROMPT},
        {"role": "user", "content": with_context(question, previous)},
    ]


def is_small_talk(question, chat, history=()):
    previous = previous_turn(history)
    reply = complete(chat, route_messages(question, previous))
    actions = parse_actions(reply)
    return bool(actions) and actions <= SMALL_TALK_ACTIONS


def small_talk_messages(question, previous=None):
    return [
        {"role": "system", "content": SMALL_TALK_SYSTEM_PROMPT},
        {"role": "user", "content": with_context(question, previous)},
    ]


def attitude_messages(question, previous=None):
    return [
        {"role": "system", "content": ATTITUDE_SYSTEM_PROMPT},
        {"role": "user", "content": with_context(question, previous)},
    ]


def small_talk_reply(question, chat, history=()):
    previous = previous_turn(history)
    attitude = complete(chat, attitude_messages(question, previous))
    if attitude == NEGATIVE_LABEL:
        return NEGATIVE_REPLY
    return complete(chat, small_talk_messages(question, previous))
