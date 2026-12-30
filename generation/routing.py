"""Classify what a message does in the conversation, and answer small talk without searching."""
import string

from generation.history import clip_turn
from generation.model_call import complete

ROUTE_SYSTEM_PROMPT = (
    "Một tin nhắn có thể làm nhiều việc cùng lúc. Liệt kê MỌI việc người dùng làm trong tin nhắn mới nhất gửi "
    "chatbot hỏi đáp tài liệu nội bộ, xét trong hội thoại:\n"
    "REACT: bày tỏ thái độ hoặc cảm xúc về câu trả lời hay về chatbot: khen, chê, mỉa mai, giận, ngạc nhiên, "
    "mất tin tưởng, phàn nàn chung chung về câu trả lời hoặc việc hỏi đáp mà không nêu chủ đề, dữ kiện nào cần tra; "
    "kể cả chê sai hoặc hỏi vặn mà không nói rõ sai ở đâu.\n"
    "SOCIAL: chào hỏi, cảm ơn, tạm biệt, hoặc hỏi về chính bạn (chatbot hỏi đáp tài liệu này): là ai, giúp được gì, "
    "cách dùng chatbot. Chỉ tính là SOCIAL khi đối tượng được hỏi là bạn; nếu đối tượng là một người, chức danh, "
    "phòng ban, phần mềm hay sản phẩm khác trong tài liệu, kể cả khi tên gọi giống nhau, thì đó là nội dung tài "
    "liệu và là ASK, không phải SOCIAL. Lượt trước chỉ để hiểu ngữ cảnh; đối tượng của tin nhắn mới nhất do chính "
    "câu mới nhất quyết định.\n"
    "ASK: hỏi về nội dung tài liệu, kể cả hỏi về kho tài liệu hay danh sách tài liệu đã nạp, nêu một chủ đề "
    "(kể cả một cụm danh từ đứng một mình), đưa ra một chi tiết "
    "cụ thể khác với câu trả lời, nhắc lại chủ đề hoặc điều người dùng đã hỏi kể cả trong lời chê trách, "
    "nhờ chatbot giúp kể cả khi chưa nói rõ việc gì, hoặc yêu cầu chatbot làm tiếp, làm lại, kiểm tra lại. "
    "Câu hỏi yêu cầu xác nhận hay kiểm chứng thông tin là ASK; câu cảm thán ngạc nhiên hay mất tin tưởng là REACT. "
    "Hỏi về chính bạn không phải là ASK.\n"
    "Tin nhắn vừa bày tỏ thái độ vừa nêu nội dung cần tra thì có cả REACT và ASK. "
    "Tin nhắn chỉ đánh giá câu trả lời, đồng ý, ngạc nhiên hay bỏ cuộc mà không nêu nội dung nào thì chỉ có "
    "REACT, không thêm ASK. Đồng ý ở đây là đồng ý với câu trả lời; còn nhận lời một việc chatbot vừa đề nghị "
    "làm thì là ASK. "
    "Mọi tin nhắn phải có ít nhất một nhãn; nếu không rõ là REACT hay SOCIAL thì liệt kê ASK.\n"
    "Chỉ trả về các nhãn có trong tin nhắn, cách nhau bằng dấu phẩy, không giải thích."
)
SMALL_TALK_LABEL = "CHAT"
SMALL_TALK_SYSTEM_PROMPT = (
    "Bạn là chatbot hỏi đáp tài liệu nội bộ. Tin nhắn mới nhất của người dùng không hỏi gì về tài liệu: "
    "họ đang xã giao, hỏi về chính bạn, hoặc phản ứng với câu trả lời trước. Bạn chỉ là chatbot hỏi đáp tài liệu "
    "này, không phải người, chức danh, phòng ban, phần mềm hay sản phẩm nào trong tài liệu. "
    "Đáp lại đúng điều họ vừa nói, bằng tiếng Việt, 1-2 câu, tự nhiên, không chào lại giữa hội thoại. "
    "Nếu tin nhắn không có phần Lượt trước thì đây là tin nhắn đầu tiên: không nhắc đến cuộc trao đổi hay tài liệu "
    "đã trao đổi trước đó.\n"
    "Không xin lỗi và không nhắc đến góp ý hay việc cải thiện.\n"
    "Việc bạn làm được: trả lời câu hỏi từ tài liệu đã nạp kèm nguồn, và tóm tắt một tài liệu. "
    "Không nhận làm việc nào khác. Không nêu nội dung cụ thể của tài liệu. Nếu được hỏi bạn là model nào, "
    "nói rằng bạn không có thông tin đó."
)
ATTITUDE_SYSTEM_PROMPT = (
    "Người dùng vừa gửi một tin nhắn cho chatbot hỏi đáp tài liệu. Xác định thái độ thể hiện trong chính tin nhắn "
    "mới nhất; lượt trước chỉ để hiểu ngữ cảnh, câu trả lời trước không tìm thấy thông tin "
    "không có nghĩa là họ đang chê.\n"
    "NEGATIVE: không hài lòng: chê, chửi, mỉa mai, giận, thất vọng, nói câu trả lời sai, kém hoặc khó hiểu.\n"
    "POSITIVE: hài lòng: khen, kể cả khen bằng tiếng lóng, cảm ơn, đồng ý, đã hiểu.\n"
    "QUESTION: đặt câu hỏi để biết về chính chatbot: là ai, làm được gì, dùng thế nào; nhận xét hay chửi "
    "chatbot không phải là câu hỏi.\n"
    "NEUTRAL: chào hỏi, tạm biệt, đùa vui hoặc không rõ thái độ.\n"
    "Chỉ trả về đúng một từ: NEGATIVE, POSITIVE, QUESTION hoặc NEUTRAL."
)
SMALL_TALK_FALLBACK = "Tôi có thể giúp bạn tra cứu thông tin trong tài liệu nội bộ."
HELP_REPLY = "Tôi có thể giúp bạn tra cứu thông tin trong tài liệu nội bộ."
HELP_SYSTEM_PROMPT = (
    "Người dùng vừa gửi một tin nhắn cho chatbot hỏi đáp tài liệu. Tin nhắn có phải là lời nhờ giúp hoặc kêu cần "
    "giúp mà chưa nói rõ việc gì cần làm không? Chê chatbot không giúp được, nhận xét, khen, chào hỏi hay câu hỏi "
    "khác không phải là nhờ giúp.\n"
    "Chỉ trả lời đúng một từ: YES nếu là lời nhờ giúp hoặc kêu cần giúp chung chung chưa nêu rõ việc, "
    "NO nếu không phải.\n"
    "Chỉ trả lời đúng một từ: YES hoặc NO."
)
HELP_LABEL = "YES"
UNCLEAR_REACTION_REPLY = (
    "Cảm ơn bạn đã phản hồi, xin lỗi nếu câu trả lời chưa như bạn mong muốn. "
    "Tôi sẽ ghi nhận để tối ưu cho những lần sau."
)
NEGATIVE_LABEL = "NEGATIVE"
POSITIVE_LABEL = "POSITIVE"
QUESTION_LABEL = "QUESTION"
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
        label = normalize_label(part)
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
            f"Chatbot: {previous.answer}\n\nTin nhắn mới nhất: {question}")


def route_messages(question, previous=None):
    return [
        {"role": "system", "content": ROUTE_SYSTEM_PROMPT},
        {"role": "user", "content": with_context(question, previous)},
    ]


def route_actions(question, chat, history=()):
    """The actions of the latest message; SOCIAL with a previous turn gets one retry without it."""
    previous = previous_turn(history)
    reply = complete(chat, route_messages(question, previous))
    actions = parse_actions(reply)
    if previous is not None and actions == frozenset({"SOCIAL"}):
        without_previous = parse_actions(complete(chat, route_messages(question)))
        if not is_small_talk_actions(without_previous):
            return without_previous
    return actions


def is_small_talk_actions(actions):
    return bool(actions) and actions <= SMALL_TALK_ACTIONS


def is_challenge_actions(actions):
    return "ASK" in actions and "REACT" in actions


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


def help_messages(question, previous=None):
    return [
        {"role": "system", "content": HELP_SYSTEM_PROMPT},
        {"role": "user", "content": with_context(question, previous)},
    ]


def normalize_label(reply):
    """The label without surrounding whitespace, punctuation or markdown marks, in upper case."""
    return reply.strip(string.punctuation + string.whitespace).upper()


def is_unclear_reaction(actions, attitude):
    if "REACT" not in actions:
        return False
    if attitude in (POSITIVE_LABEL, NEGATIVE_LABEL):
        return False
    if "SOCIAL" in actions and attitude == QUESTION_LABEL:
        return False
    return True


def is_bare_help_request(question, chat, history=()):
    previous = previous_turn(history)
    reply = complete(chat, help_messages(question, previous))
    return normalize_label(reply) == HELP_LABEL


def small_talk_reply(question, chat, history, actions):
    previous = previous_turn(history)
    attitude = normalize_label(complete(chat, attitude_messages(question, previous)))
    if attitude == QUESTION_LABEL and previous is not None:
        attitude = normalize_label(complete(chat, attitude_messages(question)))
    if attitude == NEGATIVE_LABEL:
        return NEGATIVE_REPLY
    if is_unclear_reaction(actions, attitude):
        if is_bare_help_request(question, chat, history):
            return HELP_REPLY
        return UNCLEAR_REACTION_REPLY
    reply = complete(chat, small_talk_messages(question, previous))
    if not reply:
        return SMALL_TALK_FALLBACK
    return reply
