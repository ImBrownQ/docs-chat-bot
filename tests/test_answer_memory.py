import json
import unittest

from langchain_core.messages import AIMessage

from generation.answer import answer_question
from generation.history import HistoryTurn
from generation.prompt import (
    ANSWER_RULE,
    CHALLENGE_ANSWER_RULE,
    CHUNK_SEPARATOR,
    CURRENT_EVIDENCE_RULE,
    NOT_FOUND,
    SEARCH_CALL_ID,
    SYSTEM_PROMPT,
    build_messages,
    history_text,
    numbered_chunk,
    search_call,
)
from generation.rewrite import RewriteError
from generation.routing import ATTITUDE_SYSTEM_PROMPT, ROUTE_SYSTEM_PROMPT, SMALL_TALK_SYSTEM_PROMPT
from tests.chat_fakes import route_reply
from tests.store_fakes import stored_table
from tests.test_answer import FixedChat
from tests.test_generation_rewrite import RecordingChat as ScriptedChat
from tests.test_retriever import retriever_for


class RecordingChat:
    model = "fake-chat"

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def invoke(self, messages):
        routed = route_reply(messages)
        if routed is not None:
            return routed
        self.sent.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return AIMessage(content=reply)


class RecordingRetriever:
    def __init__(self, documents):
        self.documents = documents
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return self.documents


HISTORY = (
    HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?", "Hợp đồng có thời hạn 24 tháng [1]."),
)


def old_prompt_messages(question, chunks, history=()):
    user_blocks = []
    if history:
        user_blocks.append(history_text(history))
    user_blocks.append(f"Câu hỏi: {question}")
    result_blocks = []
    if history:
        result_blocks.append(CURRENT_EVIDENCE_RULE)
    for number, chunk in enumerate(chunks, 1):
        result_blocks.append(numbered_chunk(number, chunk))
    result_blocks.append(ANSWER_RULE)
    result_blocks.append(f"Câu hỏi: {question}")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": CHUNK_SEPARATOR.join(user_blocks)},
        {"role": "assistant", "content": "", "tool_calls": [search_call(question)]},
        {"role": "tool", "tool_call_id": SEARCH_CALL_ID,
         "content": CHUNK_SEPARATOR.join(result_blocks)},
    ]


class PromptHistoryTest(unittest.TestCase):
    def setUp(self):
        from tests.test_citations import labelled_chunk
        self.chunks = [labelled_chunk(pages=(2,), text="đoạn hiện tại một"),
                       labelled_chunk(index=1, text="đoạn hiện tại hai")]

    def test_no_history_keeps_the_old_prompt_shape(self):
        messages = build_messages("Hỏi gì?", self.chunks)

        self.assertEqual(messages[0]["content"], SYSTEM_PROMPT)
        self.assertEqual(messages[1]["content"], "Câu hỏi: Hỏi gì?")
        self.assertNotIn(CURRENT_EVIDENCE_RULE, messages[3]["content"])

    def test_history_is_marked_as_context_and_current_chunks_are_the_only_evidence(self):
        messages = build_messages("Còn phạt thì sao?", self.chunks, HISTORY)

        self.assertEqual(messages[0]["content"], SYSTEM_PROMPT)
        user = messages[1]["content"]
        self.assertIn("Ngữ cảnh hội thoại", user)
        self.assertIn("Hợp đồng có thời hạn 24 tháng [1].", user)
        self.assertTrue(user.endswith("Câu hỏi: Còn phạt thì sao?"))
        found = messages[3]["content"]
        self.assertNotIn("Hợp đồng có thời hạn 24 tháng [1].", found)
        self.assertIn("Chỉ các đoạn tài liệu", found)
        self.assertIn("không dùng lại", found.casefold())
        self.assertIn("[1] (a.pdf · trang 2 · A > B)\nđoạn hiện tại một", found)
        self.assertIn("[2] (a.pdf · trang 3–4 · A > B)\nđoạn hiện tại hai", found)
        self.assertTrue(found.endswith("Câu hỏi: Còn phạt thì sao?"))

    def test_default_with_history_equals_the_old_messages(self):
        question = "Còn phạt thì sao?"

        messages = build_messages(question, self.chunks, HISTORY)

        self.assertEqual(messages, old_prompt_messages(question, self.chunks, HISTORY))

    def test_explicit_false_with_history_equals_the_old_messages(self):
        question = "Còn phạt thì sao?"

        messages = build_messages(question, self.chunks, HISTORY, is_challenge=False)

        self.assertEqual(messages, old_prompt_messages(question, self.chunks, HISTORY))

    def test_challenge_with_history_adds_the_rule_after_answer_rule(self):
        question = "Còn phạt thì sao?"

        messages = build_messages(question, self.chunks, HISTORY, is_challenge=True)

        expected = old_prompt_messages(question, self.chunks, HISTORY)
        old_result = expected[3]["content"]
        new_result = old_result.replace(
            f"{ANSWER_RULE}{CHUNK_SEPARATOR}",
            f"{ANSWER_RULE}{CHUNK_SEPARATOR}{CHALLENGE_ANSWER_RULE}{CHUNK_SEPARATOR}",
        )
        expected[3]["content"] = new_result
        self.assertEqual(messages, expected)

    def test_challenge_rule_asks_to_repeat_the_wrong_value_and_compare_differing_answers(self):
        self.assertIn("nêu lại chính giá trị sai của câu đó", CHALLENGE_ANSWER_RULE)
        self.assertIn("nêu giá trị nào đúng, giá trị nào sai", CHALLENGE_ANSWER_RULE)

    def test_challenge_without_history_equals_the_old_messages(self):
        messages = build_messages("Hỏi gì?", self.chunks, is_challenge=True)

        self.assertEqual(messages, old_prompt_messages("Hỏi gì?", self.chunks))


class AnswerWithMemoryTest(unittest.TestCase):
    def setUp(self):
        self.table = stored_table()
        self.retriever = retriever_for(self.table)

    def test_without_history_uses_the_original_question_and_one_answer_call_besides_classifier(self):
        chat = RecordingChat(["Trả lời [1]."])

        answer = answer_question("Hỏi gì?", self.retriever, chat)

        self.assertEqual(len(chat.sent), 1)
        self.assertEqual(answer.rewritten_question, "")
        self.assertIn("Câu hỏi: Hỏi gì?", chat.sent[0][1]["content"])
        self.assertNotIn("Ngữ cảnh hội thoại", chat.sent[0][1]["content"])

    def test_with_history_rewrites_before_retrieval_and_uses_rewritten_query_for_search(self):
        chat = RecordingChat(["Điều khoản phạt trong hợp đồng A-1205 là gì?", "Mức phạt là 5 triệu [2]."])
        retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

        answer = answer_question("Còn điều khoản phạt thì sao?", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, ["Điều khoản phạt trong hợp đồng A-1205 là gì?"])
        self.assertEqual(len(chat.sent), 2)
        self.assertEqual(answer.rewritten_question, "Điều khoản phạt trong hợp đồng A-1205 là gì?")
        search_call = chat.sent[1][2]["tool_calls"][0]
        self.assertEqual(json.loads(search_call["function"]["arguments"]), {"query": retriever.queries[0]})
        final_user = chat.sent[1][1]["content"]
        self.assertIn("Ngữ cảnh hội thoại", final_user)
        self.assertIn("Hợp đồng có thời hạn 24 tháng [1].", final_user)
        self.assertTrue(final_user.endswith("Câu hỏi: Còn điều khoản phạt thì sao?"))

    def test_new_citations_only_point_to_current_chunks_not_history_citations(self):
        history = (HistoryTurn("Câu cũ", "Câu trả lời cũ [2]."),)
        chat = RecordingChat(["Câu hỏi độc lập?", "Theo đoạn [2] mức phạt là 5 triệu."])
        current = retriever_for(self.table).invoke("nhân viên làm tại nhà")

        answer = answer_question("Còn phạt thì sao?", RecordingRetriever(current), chat, history=history)

        number, chunk = answer.citations[0]
        self.assertEqual(number, 2)
        self.assertEqual(chunk, answer.chunks[1])
        self.assertIn("[2] (a.pdf · trang 1 · Chương 1)", chat.sent[1][3]["content"])

    def test_rewrite_failure_does_not_retrieve_or_call_the_answer_model(self):
        chat = RecordingChat(["   "])
        retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

        with self.assertRaises(RewriteError):
            answer_question("Còn phạt thì sao?", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 1)

    def test_rewrite_model_error_does_not_retrieve_or_answer(self):
        chat = RecordingChat([ConnectionError("refused")])
        retriever = RecordingRetriever([])

        with self.assertRaises(RewriteError):
            answer_question("Còn phạt thì sao?", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 1)

    def test_small_talk_with_history_does_not_rewrite_or_retrieve_and_shows_previous_turn_to_all(self):
        chat = ScriptedChat(["SOCIAL", "SOCIAL", "POSITIVE", "Chào bạn!"])
        retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

        answer = answer_question("hi", retriever, chat, history=HISTORY)

        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 4)
        self.assertEqual([messages[0]["content"] for messages in chat.sent],
                         [ROUTE_SYSTEM_PROMPT, ROUTE_SYSTEM_PROMPT, ATTITUDE_SYSTEM_PROMPT,
                          SMALL_TALK_SYSTEM_PROMPT])
        self.assertEqual(chat.sent[1][1], {"role": "user", "content": "Tin nhắn mới nhất: hi"})
        for index in (0, 2, 3):
            user_message = chat.sent[index][1]
            self.assertIn("Lượt trước", user_message["content"])
            self.assertIn("Hợp đồng có thời hạn 24 tháng [1].", user_message["content"])
            self.assertTrue(user_message["content"].endswith("Tin nhắn mới nhất: hi"))
        self.assertEqual(answer.rewritten_question, "")
        self.assertEqual(answer.text, "Chào bạn!")
        self.assertEqual(answer.chunks, ())
        self.assertTrue(answer.cited)
        self.assertFalse(answer.not_found)

    def test_challenge_keeps_a_reply_with_valid_citations_that_mentions_earlier_not_found(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?",
                               "Không tìm thấy thông tin này trong tài liệu."),)
        text = ("Lúc nãy tôi báo không tìm thấy thông tin này trong tài liệu. "
                "Thực ra hợp đồng có thời hạn 24 tháng [1].")
        chat = ScriptedChat(["ASK, REACT", "Thời hạn hợp đồng A-1205 là bao lâu?", text])
        retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

        answer = answer_question("ủa sao hồi nãy bảo không tìm thấy?", retriever, chat, history=history)

        self.assertEqual(answer.text, text)
        self.assertFalse(answer.not_found)
        self.assertTrue(answer.cited)
        self.assertEqual(answer.citations[0][0], 1)
        self.assertEqual(len(chat.sent), 3)
        self.assertEqual(retriever.queries, ["Thời hạn hợp đồng A-1205 là bao lâu?"])

    def messages_to_answer(self, labels, message, rewritten):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?", NOT_FOUND),
                   HistoryTurn("Tiền thuê bao nhiêu?", "18.000.000 đồng [1]."))
        chat = ScriptedChat([labels, f"Câu hỏi viết lại: {rewritten}", "24 tháng [1]."])
        retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))
        answer_question(message, retriever, chat, history=history)
        return chat.sent[2]

    def test_an_old_question_asked_again_is_the_question_to_answer(self):
        old_question = "Thời hạn hợp đồng A-1205 là bao lâu?"
        message = "cái trước câu tiền thuê ấy"
        for labels, shown_as_asked in (("ASK", old_question), ("ASK, REACT", message)):
            with self.subTest(labels=labels):
                messages = self.messages_to_answer(labels, message, old_question)

                self.assertTrue(messages[1]["content"].endswith(f"Câu hỏi: {shown_as_asked}"))
                self.assertTrue(messages[3]["content"].endswith(f"Câu hỏi: {old_question}"))

    def test_a_challenge_without_a_usable_rewrite_is_answered_about_the_latest_question(self):
        messages = self.messages_to_answer("ASK, REACT", "nhầm rồi đó, tính lại đi", "không có")

        self.assertTrue(messages[1]["content"].endswith("Câu hỏi: nhầm rồi đó, tính lại đi"))
        self.assertTrue(messages[3]["content"].endswith("Câu hỏi: Tiền thuê bao nhiêu?"))

    def test_a_new_question_after_a_not_found_turn_is_answered_as_the_user_wrote_it(self):
        for labels in ("ASK", "ASK, REACT"):
            with self.subTest(labels=labels):
                messages = self.messages_to_answer(labels, "còn tiền cọc?", "Tiền cọc căn A-1205 là bao nhiêu?")

                self.assertTrue(messages[3]["content"].endswith("Câu hỏi: còn tiền cọc?"))

    def test_challenge_returning_exact_not_found_is_still_not_found(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?",
                               "Hợp đồng có thời hạn 24 tháng [1]."),)
        chat = ScriptedChat(["ASK, REACT", "Thời hạn hợp đồng A-1205 là bao lâu?", NOT_FOUND])
        retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

        answer = answer_question("ủa sao hồi nãy bảo không tìm thấy?", retriever, chat, history=history)

        self.assertTrue(answer.not_found)
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.citations, ())

    def test_challenge_not_found_with_a_citation_or_lead_in_is_still_not_found(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?",
                               "Không tìm thấy thông tin này trong tài liệu."),)
        texts = [
            "Không tìm thấy thông tin này trong tài liệu [1].",
            "Không tìm thấy thông tin này trong tài liệu. Ghi chú: xem đoạn [1].",
            "Theo tài liệu:\nKhông tìm thấy thông tin này trong tài liệu [1].",
        ]
        for text in texts:
            with self.subTest(text=text):
                chat = ScriptedChat(["ASK, REACT", "Thời hạn hợp đồng A-1205 là bao lâu?", text])
                retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

                answer = answer_question("ủa sao hồi nãy bảo không tìm thấy?", retriever, chat, history=history)

                self.assertTrue(answer.not_found)
                self.assertEqual(answer.text, NOT_FOUND)
                self.assertEqual(answer.citations, ())

    def test_challenge_short_pointer_after_not_found_is_still_not_found(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?",
                               "Không tìm thấy thông tin này trong tài liệu."),)
        texts = [
            "Xin lỗi, không tìm thấy thông tin này trong tài liệu. Ghi chú: xem đoạn [1].",
            "Câu trả lời trước đúng: không tìm thấy thông tin này trong tài liệu. Xem đoạn [1].",
            "Lúc nãy tôi báo không tìm thấy thông tin này trong tài liệu. Xem [1].",
        ]
        for text in texts:
            with self.subTest(text=text):
                chat = ScriptedChat(["ASK, REACT", "Thời hạn hợp đồng A-1205 là bao lâu?", text])
                retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

                answer = answer_question("ủa sao hồi nãy bảo không tìm thấy?", retriever, chat, history=history)

                self.assertTrue(answer.not_found)
                self.assertEqual(answer.text, NOT_FOUND)
                self.assertEqual(answer.citations, ())

    def test_challenge_keeps_a_real_answer_after_not_found(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?",
                               "Không tìm thấy thông tin này trong tài liệu."),)
        texts = [
            "Lúc nãy tôi báo không tìm thấy thông tin này trong tài liệu. "
            "Thực ra hợp đồng có thời hạn 24 tháng [1].",
            "Lúc nãy tôi báo không tìm thấy thông tin này trong tài liệu. "
            "Thực ra là năm ngày [1].",
        ]
        for text in texts:
            with self.subTest(text=text):
                chat = ScriptedChat(["ASK, REACT", "Thời hạn hợp đồng A-1205 là bao lâu?", text])
                retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

                answer = answer_question("ủa sao hồi nãy bảo không tìm thấy?", retriever, chat, history=history)

                self.assertFalse(answer.not_found)
                self.assertEqual(answer.text, text)
                self.assertTrue(answer.cited)
                self.assertEqual(answer.citations[0][0], 1)

    def test_challenge_reply_opening_with_not_found_is_reduced_like_a_normal_turn(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?",
                               "Không tìm thấy thông tin này trong tài liệu."),)
        text = ("Không tìm thấy thông tin này trong tài liệu. "
                "Thực ra hợp đồng có thời hạn 24 tháng [1].")
        chat = ScriptedChat(["ASK, REACT", "Thời hạn hợp đồng A-1205 là bao lâu?", text])
        retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

        answer = answer_question("ủa sao hồi nãy bảo không tìm thấy?", retriever, chat, history=history)

        self.assertTrue(answer.not_found)
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.citations, ())

    def test_non_challenge_turn_keeps_the_old_not_found_rule(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205 là bao lâu?",
                               "Không tìm thấy thông tin này trong tài liệu."),)
        texts = [
            "Không tìm thấy thông tin này trong tài liệu [1].",
            "Không tìm thấy thông tin này trong tài liệu. Ghi chú: xem đoạn [1].",
            "Theo tài liệu:\nKhông tìm thấy thông tin này trong tài liệu [1].",
            "Lúc nãy tôi báo không tìm thấy thông tin này trong tài liệu. "
            "Thực ra hợp đồng có thời hạn 24 tháng [1].",
        ]
        for text in texts:
            with self.subTest(text=text):
                chat = ScriptedChat(["ASK", "Thời hạn hợp đồng A-1205 là bao lâu?", text])
                retriever = RecordingRetriever(retriever_for(self.table).invoke("nhân viên làm tại nhà"))

                answer = answer_question("Thời hạn hợp đồng A-1205 là bao lâu?", retriever, chat, history=history)

                self.assertTrue(answer.not_found)
                self.assertEqual(answer.text, NOT_FOUND)
                self.assertEqual(answer.citations, ())

    def test_history_without_answers_behaves_like_no_history(self):
        chat = FixedChat("Trả lời [1].")
        from generation.history import turns_from_exchanges

        self.assertEqual(turns_from_exchanges([type("E", (), {"question": "Lỗi", "answer": None})()]), ())
        answer = answer_question("Hỏi gì?", self.retriever, chat, history=())
        self.assertEqual(len(chat.sent), 1)
        self.assertEqual(answer.rewritten_question, "")


if __name__ == "__main__":
    unittest.main()
