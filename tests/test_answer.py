import dataclasses
import unittest

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from generation.answer import answer_question, says_not_found
from generation.history import HistoryTurn
from generation.prompt import ANSWER_RULE, CHALLENGE_ANSWER_RULE, CHUNK_SEPARATOR, NOT_FOUND
from generation.rewrite import CHALLENGE_REWRITE_RULE, REWRITE_SYSTEM_PROMPT
from generation.routing import (
    ATTITUDE_SYSTEM_PROMPT,
    HELP_REPLY,
    HELP_SYSTEM_PROMPT,
    NEGATIVE_REPLY,
    ROUTE_SYSTEM_PROMPT,
    SMALL_TALK_SYSTEM_PROMPT,
    UNCLEAR_REACTION_REPLY,
)
from ingestion.ollama import OllamaError
from retrieval.retriever import EmptyIndexError, chunk_to_document
from tests.chat_fakes import route_reply
from tests.store_fakes import memory_table, stored_table
from tests.test_citations import labelled_chunk
from tests.test_generation_rewrite import RecordingChat as ScriptedChat
from tests.test_retriever import retriever_for


class FixedChat:
    """Answers every non-classifier call with the same text and keeps those messages."""
    model = "fake-chat"

    def __init__(self, text):
        self.text = text
        self.sent = []
        self.route_calls = 0

    def invoke(self, messages):
        reply = route_reply(messages)
        if reply is not None:
            self.route_calls += 1
            return reply
        self.sent.append(messages)
        return AIMessage(content=self.text)


def refuse_connection(messages):
    """What the ollama library raises when the server is down."""
    raise ConnectionError("Failed to connect to Ollama.")


class RecordingRetriever:
    def __init__(self, table=None):
        self.base = retriever_for(table or stored_table())
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return self.base.invoke(query)


def ask(text):
    return answer_question("Hỏi gì?", retriever_for(stored_table()), FixedChat(text))


class AnswerQuestionTest(unittest.TestCase):
    def test_answer_with_citation(self):
        answer = ask("Nhân viên làm tại nhà hai ngày [1].")

        self.assertTrue(answer.cited)
        self.assertFalse(answer.not_found)
        self.assertEqual(len(answer.citations), 1)
        number, chunk = answer.citations[0]
        self.assertEqual(number, 1)
        self.assertEqual(chunk.chunk_id, "data/a.pdf#0")

    def test_table_parts_are_numbered_in_reading_order(self):
        first = dataclasses.replace(labelled_chunk(index=3, text="đầu bảng"), table_id="a#table-1", table_part=0)
        last = dataclasses.replace(labelled_chunk(index=4, text="cuối bảng"), table_id="a#table-1", table_part=1)
        found = [chunk_to_document(last), chunk_to_document(first)]
        chat = FixedChat("Cuối bảng [2].")

        answer = answer_question("Hỏi gì?", RunnableLambda(lambda question: found), chat)

        self.assertEqual(answer.chunks, (first, last))
        self.assertEqual(answer.citations, ((2, last),))
        self.assertIn("đầu bảng\n\n[2]", chat.sent[0][3]["content"])

    def test_answer_without_citation_is_flagged(self):
        answer = ask("Nhân viên làm tại nhà hai ngày.")

        self.assertIs(answer.cited, False)
        self.assertEqual(answer.citations, ())

    def test_out_of_range_number_is_not_a_citation(self):
        self.assertIs(ask("Câu trả lời [9].").cited, False)

    def test_not_found_answer_counts_as_cited(self):
        answer = ask(NOT_FOUND)

        self.assertTrue(answer.not_found)
        self.assertTrue(answer.cited)
        self.assertEqual(answer.citations, ())

    def test_not_found_drops_what_the_model_added(self):
        answer = ask(f"{NOT_FOUND}\n\n*Lưu ý: đoạn [1] có biểu đồ.*")

        self.assertTrue(answer.not_found)
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.citations, ())

    def test_lowercase_not_found_after_a_lead_in_is_not_found(self):
        # verbatim answer to gs_docx_07_ta_trinh_mua_sam-note, eval report of 17/12/2026
        text = ("Dựa trên tài liệu được cung cấp, không tìm thấy thông tin này trong tài liệu.\n\n"
                "*Lưu ý: Tài liệu [1] chỉ nêu lý do mua (6 xe mới vì 2 xe cũ hỏng), tài liệu [4] mô tả quy trình "
                "phê duyệt chung cho việc đăng ký nhân sự linh hoạt chứ không phải quy trình cụ thể cho tờ trình "
                "mua sắm xe đẩy, và tài liệu [5] là hợp đồng dịch vụ vệ sinh kho.*")

        answer = ask(text)

        self.assertTrue(answer.not_found)
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.citations, ())

    def test_chat_receives_the_found_chunks(self):
        chat = FixedChat("ok [1]")

        answer_question("Hỏi gì?", retriever_for(stored_table()), chat)

        self.assertIn("[1] (a.pdf · trang 1 · Chương 1)", chat.sent[0][3]["content"])

    def test_answer_keeps_every_found_chunk(self):
        answer = ask("Nhân viên làm tại nhà hai ngày [1].")

        self.assertEqual(len(answer.chunks), 5)
        self.assertEqual(answer.chunks[0].chunk_id, "data/a.pdf#0")

    def test_not_found_keeps_found_chunks(self):
        self.assertEqual(len(ask(NOT_FOUND).chunks), 5)

    def test_empty_index_propagates_without_sending_an_answer_prompt_after_one_classifier_call(self):
        chat = FixedChat("ok")
        table = memory_table()

        with self.assertRaises(EmptyIndexError):
            answer_question("Hỏi gì?", retriever_for(table), chat)

        self.assertEqual(chat.sent, [])
        self.assertEqual(chat.route_calls, 1)

    def test_ollama_down_while_answering_raises_ollama_error(self):
        chat = FixedChat("ok")
        chat.invoke = refuse_connection

        with self.assertRaises(OllamaError) as caught:
            answer_question("Hỏi gì?", retriever_for(stored_table()), chat)

        self.assertEqual(caught.exception.hint, "ollama serve")


class SmallTalkTest(unittest.TestCase):
    def test_small_talk_answers_without_searching(self):
        chat = ScriptedChat(["SOCIAL", "NEUTRAL", "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu."])
        retriever = RecordingRetriever()

        answer = answer_question("hi", retriever, chat)

        self.assertEqual(answer.text, "Chào bạn! Tôi có thể trả lời câu hỏi từ tài liệu.")
        self.assertEqual(answer.citations, ())
        self.assertIs(answer.cited, True)
        self.assertIs(answer.not_found, False)
        self.assertEqual(answer.chunks, ())
        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 3)

    def test_negative_gives_the_fixed_reply_with_exactly_two_calls_and_no_search(self):
        chat = ScriptedChat(["REACT", "NEGATIVE"])
        retriever = RecordingRetriever()

        answer = answer_question("sai bét", retriever, chat)

        self.assertEqual(answer.text, NEGATIVE_REPLY)
        self.assertEqual(answer.citations, ())
        self.assertIs(answer.cited, True)
        self.assertIs(answer.not_found, False)
        self.assertEqual(answer.chunks, ())
        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 2)
        self.assertEqual(chat.sent[0][0]["content"], ROUTE_SYSTEM_PROMPT)
        self.assertEqual(chat.sent[1][0]["content"], ATTITUDE_SYSTEM_PROMPT)
        self.assertEqual(chat.sent[1][1]["content"], "Tin nhắn mới nhất: sai bét")

    def test_unclear_pure_reaction_returns_fixed_reply_with_three_calls_and_no_search(self):
        for attitude in ("NEUTRAL", "QUESTION", "", "UNKNOWN"):
            with self.subTest(attitude=attitude):
                chat = ScriptedChat(["REACT", attitude, "NO"])
                retriever = RecordingRetriever()

                answer = answer_question("bot như cc", retriever, chat)

                self.assertEqual(answer.text, UNCLEAR_REACTION_REPLY)
                self.assertNotIn("?", answer.text)
                self.assertTrue(answer.is_small_talk)
                self.assertEqual(answer.citations, ())
                self.assertEqual(answer.rewritten_question, "")
                self.assertEqual(retriever.queries, [])
                self.assertEqual(len(chat.sent), 3)
                self.assertEqual(chat.sent[0][0]["content"], ROUTE_SYSTEM_PROMPT)
                self.assertEqual(chat.sent[1][0]["content"], ATTITUDE_SYSTEM_PROMPT)
                self.assertEqual(chat.sent[2][0]["content"], HELP_SYSTEM_PROMPT)

    def test_unclear_reaction_bare_help_request_returns_help_reply_with_three_calls(self):
        history = (HistoryTurn("Câu trước?", "Không tìm thấy thông tin này trong tài liệu."),)
        chat = ScriptedChat(["REACT", "NEUTRAL", "YES"])
        retriever = RecordingRetriever()

        answer = answer_question("giúp tôi với", retriever, chat, history=history)

        self.assertEqual(answer.text, HELP_REPLY)
        self.assertTrue(answer.is_small_talk)
        self.assertEqual(answer.citations, ())
        self.assertEqual(answer.rewritten_question, "")
        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 3)
        self.assertEqual([messages[0]["content"] for messages in chat.sent],
                         [ROUTE_SYSTEM_PROMPT, ATTITUDE_SYSTEM_PROMPT, HELP_SYSTEM_PROMPT])
        for _system_message, user_message in chat.sent:
            self.assertIn("Không tìm thấy thông tin này trong tài liệu.", user_message["content"])
            self.assertTrue(user_message["content"].endswith("Tin nhắn mới nhất: giúp tôi với"))

    def test_question_attitude_after_history_is_rechecked_and_returns_negative_reply(self):
        history = (HistoryTurn(
            "giúp tôi với",
            'Tôi xin lỗi, nhưng không tìm thấy thông tin liên quan đến câu hỏi "giúp tôi với".',
        ),)
        chat = ScriptedChat(["REACT", "QUESTION", "NEGATIVE"])
        retriever = RecordingRetriever()

        answer = answer_question("bot như cc", retriever, chat, history=history)

        self.assertEqual(answer.text, NEGATIVE_REPLY)
        self.assertTrue(answer.is_small_talk)
        self.assertEqual(answer.citations, ())
        self.assertEqual(answer.rewritten_question, "")
        self.assertEqual(retriever.queries, [])
        self.assertEqual(len(chat.sent), 3)
        self.assertEqual([messages[0]["content"] for messages in chat.sent],
                         [ROUTE_SYSTEM_PROMPT, ATTITUDE_SYSTEM_PROMPT, ATTITUDE_SYSTEM_PROMPT])
        self.assertIn("Lượt trước", chat.sent[1][1]["content"])
        self.assertIn("giúp tôi với", chat.sent[1][1]["content"])
        self.assertEqual(chat.sent[2][1], {"role": "user", "content": "Tin nhắn mới nhất: bot như cc"})

    def test_pure_reaction_positive_gets_the_model_reply_with_three_calls(self):
        chat = ScriptedChat(["REACT", "POSITIVE", "Hay quá!"])
        retriever = RecordingRetriever()

        answer = answer_question("hay phết", retriever, chat)

        self.assertEqual(answer.text, "Hay quá!")
        self.assertEqual(len(chat.sent), 3)
        self.assertEqual(chat.sent[2][0]["content"], SMALL_TALK_SYSTEM_PROMPT)

    def test_social_job_title_after_unrelated_turn_is_reclassified_and_searched(self):
        history = (HistoryTurn("Nghỉ phép năm được bao nhiêu ngày?",
                               "Nhân viên có 12 ngày phép năm [1]."),)
        question = "trợ lý tổng giám đốc tên gì?"
        for second_route in ("ASK", "REACT, ASK", "", "UNKNOWN"):
            with self.subTest(second_route=second_route):
                chat = ScriptedChat(["SOCIAL", second_route, question, "Tên là Nguyễn Văn A [1]."])
                retriever = RecordingRetriever()

                answer = answer_question(question, retriever, chat, history=history)

                self.assertEqual(answer.text, "Tên là Nguyễn Văn A [1].")
                self.assertFalse(answer.is_small_talk)
                self.assertEqual(answer.rewritten_question, question)
                self.assertEqual(retriever.queries, [question])
                self.assertEqual(len(chat.sent), 4)
                self.assertEqual(chat.sent[0][0]["content"], ROUTE_SYSTEM_PROMPT)
                self.assertIn("Lượt trước", chat.sent[0][1]["content"])
                self.assertIn("Nghỉ phép năm được bao nhiêu ngày?", chat.sent[0][1]["content"])
                self.assertEqual(chat.sent[1][0]["content"], ROUTE_SYSTEM_PROMPT)
                self.assertEqual(chat.sent[1][1]["content"], f"Tin nhắn mới nhất: {question}")

    def test_small_talk_is_not_rewritten_even_with_history(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205?", "Hợp đồng có thời hạn 24 tháng [1]."),)
        chat = ScriptedChat(["REACT", "POSITIVE", "Chào bạn!"])
        retriever = RecordingRetriever()

        answer = answer_question("hi", retriever, chat, history=history)

        self.assertEqual(retriever.queries, [])
        self.assertEqual(answer.rewritten_question, "")
        self.assertEqual(len(chat.sent), 3)
        self.assertEqual([messages[0]["content"] for messages in chat.sent],
                         [ROUTE_SYSTEM_PROMPT, ATTITUDE_SYSTEM_PROMPT, SMALL_TALK_SYSTEM_PROMPT])
        for _system_message, user_message in chat.sent:
            self.assertIn("Lượt trước", user_message["content"])
            self.assertIn("Hợp đồng có thời hạn 24 tháng [1].", user_message["content"])
            self.assertTrue(user_message["content"].endswith("Tin nhắn mới nhất: hi"))

    def test_search_passes_the_original_question_to_the_retriever(self):
        chat = ScriptedChat(["ASK", "Hai ngày mỗi tuần [1]."])
        retriever = RecordingRetriever()

        answer = answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(retriever.queries, ["Hỏi gì?"])
        self.assertEqual(answer.rewritten_question, "")
        self.assertEqual(answer.text, "Hai ngày mỗi tuần [1].")
        self.assertEqual(len(chat.sent), 2)

    def test_search_with_history_passes_the_rewritten_question_to_the_retriever(self):
        history = (HistoryTurn("Hợp đồng thuê A-1205 có thời hạn bao lâu?", "Hai mươi bốn tháng [1]."),)
        chat = ScriptedChat(["ASK", "Thời hạn hợp đồng A-1205 là bao lâu?", "Hai mươi bốn tháng [1]."])
        retriever = RecordingRetriever()

        answer = answer_question("Bao lâu?", retriever, chat, history=history)

        self.assertEqual(retriever.queries, ["Thời hạn hợp đồng A-1205 là bao lâu?"])
        self.assertEqual(answer.rewritten_question, "Thời hạn hợp đồng A-1205 là bao lâu?")

    def test_ollama_down_while_classifying_raises_ollama_error_without_searching(self):
        chat = FixedChat("ok")
        chat.invoke = refuse_connection
        retriever = RecordingRetriever()

        with self.assertRaises(OllamaError) as caught:
            answer_question("Hỏi gì?", retriever, chat)

        self.assertEqual(caught.exception.hint, "ollama serve")
        self.assertEqual(retriever.queries, [])


class ChallengeFlowTest(unittest.TestCase):
    def test_ask_and_react_with_history_applies_both_rules_with_three_model_calls(self):
        history = (HistoryTurn("Thời hạn hợp đồng A-1205?", "Hợp đồng có thời hạn 24 tháng [1]."),)
        question = "ủa sao lúc nãy bảo không có?"
        rewritten = "Thời hạn hợp đồng A-1205 là bao lâu?"
        chat = ScriptedChat(["ASK, REACT", rewritten, "Hai mươi bốn tháng [1]."])
        retriever = RecordingRetriever()

        answer = answer_question(question, retriever, chat, history=history)

        self.assertEqual(len(chat.sent), 3)
        self.assertEqual(chat.sent[0][0]["content"], ROUTE_SYSTEM_PROMPT)
        self.assertEqual(chat.sent[1][0]["content"], f"{REWRITE_SYSTEM_PROMPT} {CHALLENGE_REWRITE_RULE}")
        result = chat.sent[2][3]["content"]
        self.assertIn(
            f"{ANSWER_RULE}{CHUNK_SEPARATOR}{CHALLENGE_ANSWER_RULE}{CHUNK_SEPARATOR}Câu hỏi: {question}",
            result,
        )
        self.assertEqual(retriever.queries, [rewritten])
        self.assertEqual(answer.rewritten_question, rewritten)
        self.assertEqual(answer.text, "Hai mươi bốn tháng [1].")


class SaysNotFoundTest(unittest.TestCase):
    def test_exact_sentence(self):
        self.assertTrue(says_not_found(NOT_FOUND))

    def test_case_is_ignored(self):
        self.assertTrue(says_not_found("KHÔNG TÌM THẤY THÔNG TIN NÀY TRONG TÀI LIỆU."))

    def test_final_period_is_optional(self):
        self.assertTrue(says_not_found("Không tìm thấy thông tin này trong tài liệu"))

    def test_other_not_found_wording_is_an_answer(self):
        self.assertFalse(says_not_found("Hạn nộp là 15/12 [1]; không tìm thấy người ký trong đoạn [2]."))

    def test_partly_answered_question_keeps_its_answer(self):
        self.assertFalse(says_not_found(
            "Hạn nộp là 15/12 [1]. Về người ký, không tìm thấy thông tin này trong tài liệu."))

    def test_answer_line_then_not_found_line_keeps_its_answer(self):
        self.assertFalse(says_not_found(f"Hạn nộp là 15/12 [1].\n{NOT_FOUND}"))

    def test_note_after_the_sentence_is_still_not_found(self):
        self.assertTrue(says_not_found(f"{NOT_FOUND} Ghi chú thêm [1]."))

    def test_lead_in_on_its_own_line(self):
        self.assertTrue(says_not_found("Theo tài liệu:\nKhông tìm thấy thông tin này trong tài liệu."))

    def test_uncited_partial_answer_keeps_its_answer(self):
        self.assertFalse(says_not_found("Phần A là 5 triệu đồng. Phần B: không tìm thấy thông tin này trong tài liệu."))

    def test_uncited_answer_line_then_not_found_keeps_its_answer(self):
        self.assertFalse(says_not_found("Hạn nộp là 15/12.\nKhông tìm thấy thông tin này trong tài liệu."))

    def test_period_in_the_lead_in_keeps_the_text(self):
        # When unsure, keep the text: the UI warns it has no citation, while dropping it would lose an answer.
        self.assertFalse(says_not_found("TP. HCM: không tìm thấy thông tin này trong tài liệu."))

    def test_citation_right_after_the_sentence(self):
        self.assertTrue(says_not_found("Không tìm thấy thông tin này trong tài liệu [1]."))

    def test_sentence_that_goes_on_is_an_answer(self):
        self.assertFalse(says_not_found(
            "Không tìm thấy thông tin này trong tài liệu, nhưng theo đoạn [2], mức phạt là 5 triệu [2]."))

    def test_answer_is_not_not_found(self):
        self.assertFalse(says_not_found("Nhân viên làm tại nhà hai ngày [1]."))


if __name__ == "__main__":
    unittest.main()
