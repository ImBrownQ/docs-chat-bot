import unicodedata
import unittest

from langchain_core.messages import AIMessage

from generation.history import HistoryTurn
from generation.prompt import NOT_FOUND
from generation.rewrite import (
    ASKED_AGAIN_RULE,
    CHALLENGE_REWRITE_RULE,
    HISTORY_HEADER,
    LATEST_QUESTION_HEADER,
    NOT_FOUND_HEADER,
    REWRITE_SYSTEM_PROMPT,
    REWRITTEN_LABEL,
    TURN_CHOICE_RULE,
    TURN_SEPARATOR,
    RewriteError,
    keep_quoted_phrases,
    repeats_old_question,
    rewrite_question,
)
from retrieval.document_filter import quoted_phrases, quoted_source


class RecordingChat:
    model = "fake-chat"

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def invoke(self, messages):
        self.sent.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return AIMessage(content=reply)


HISTORY = (
    HistoryTurn("Hợp đồng thuê căn A-1205 có thời hạn bao lâu?", "Thời hạn là 24 tháng [1]."),
)
ANSWERED_HISTORY = (*HISTORY, HistoryTurn("Lô LOT-2222 kiểm bao nhiêu?", "LOT-2222 kiểm 120 [1]."))
CHOICE_HISTORY = (
    HistoryTurn("Lô LOT-2210 có tỷ lệ lỗi bao nhiêu?", NOT_FOUND),
    HistoryTurn("Lô LOT-2222 kiểm bao nhiêu?", "LOT-2222 kiểm 120 [1]."),
)
WORKING_LINES = (
    "Họ chê câu trả lời cũ: báo không tìm thấy\n"
    "Câu hỏi mới: không có\n"
    "Câu hỏi cũ bị chê: Lô LOT-2210 có tỷ lệ lỗi bao nhiêu?\n"
)
REWRITTEN = "Tài liệu ghi tỷ lệ lỗi của lô LOT-2210 là bao nhiêu?"


def old_rewrite_messages(question, history):
    turns = TURN_SEPARATOR.join(
        f"Câu hỏi: {turn.question}\nTrả lời: {turn.answer}" for turn in history)
    user_content = f"{HISTORY_HEADER}\n{turns}{TURN_SEPARATOR}Câu hỏi tiếp theo: {question}"
    return [
        {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


class RewriteQuestionTest(unittest.TestCase):
    def test_returns_the_rewritten_question_from_the_model(self):
        chat = RecordingChat(["  Điều khoản phạt trong hợp đồng thuê căn A-1205 là gì?  "])

        rewritten = rewrite_question("Còn điều khoản phạt thì sao?", HISTORY, chat)

        self.assertEqual(rewritten, "Điều khoản phạt trong hợp đồng thuê căn A-1205 là gì?")
        self.assertEqual(len(chat.sent), 1)

    def test_prompt_has_history_and_rewrite_rules(self):
        chat = RecordingChat(["Điều khoản phạt của hợp đồng A-1205?"])

        rewrite_question("Còn điều khoản phạt thì sao?", HISTORY, chat)

        messages = chat.sent[0]
        system = messages[0]["content"]
        user = messages[1]["content"]
        self.assertIn("độc lập", system)
        self.assertIn("Không trả lời câu hỏi", system)
        self.assertIn("không bịa", system.casefold())
        self.assertIn("Hợp đồng thuê căn A-1205", user)
        self.assertIn("Thời hạn là 24 tháng [1].", user)
        self.assertIn("Còn điều khoản phạt thì sao?", user)

    def test_without_history_the_question_is_returned_without_calling_the_model(self):
        chat = RecordingChat([])

        rewritten = rewrite_question("Hỏi gì?", (), chat)

        self.assertEqual(rewritten, "Hỏi gì?")
        self.assertEqual(chat.sent, [])

    def test_challenge_appends_the_rule_to_the_system_prompt(self):
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("ủa sao lúc nãy bảo không có?", HISTORY, chat, is_challenge=True)

        self.assertEqual(chat.sent[0][0]["content"], f"{REWRITE_SYSTEM_PROMPT} {CHALLENGE_REWRITE_RULE}")
        self.assertIn("bỏ phần thái độ", CHALLENGE_REWRITE_RULE)
        self.assertIn("các số nguồn dạng [n]", CHALLENGE_REWRITE_RULE)

    def test_default_messages_equal_the_old_messages(self):
        question = "Hỏi tiếp?"
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question(question, HISTORY, chat)

        self.assertEqual(chat.sent[0], old_rewrite_messages(question, HISTORY))

    def test_explicit_false_equals_the_old_messages(self):
        question = "Hỏi tiếp?"
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question(question, HISTORY, chat, is_challenge=False)

        self.assertEqual(chat.sent[0], old_rewrite_messages(question, HISTORY))

    def test_challenge_lists_the_latest_question_and_every_question_not_found(self):
        history = (
            HistoryTurn("Lô LOT-2210 có tỷ lệ lỗi bao nhiêu?", NOT_FOUND),
            HistoryTurn("Máy DG08 bảo dưỡng ngày nào?", NOT_FOUND),
            HistoryTurn("Lô LOT-2222 kiểm bao nhiêu?", "LOT-2222 kiểm 120 [1]."),
        )
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("trả lời lại câu lúc nãy", history, chat, is_challenge=True)

        self.assertEqual(chat.sent[0][0]["content"], f"{REWRITE_SYSTEM_PROMPT} {TURN_CHOICE_RULE}")
        content = chat.sent[0][1]["content"]
        latest_block = f"{LATEST_QUESTION_HEADER}\n- Lô LOT-2222 kiểm bao nhiêu?"
        self.assertIn(f"{latest_block}{TURN_SEPARATOR}{NOT_FOUND_HEADER}", content)
        listed = content.split(NOT_FOUND_HEADER)[1].split(TURN_SEPARATOR)[0]
        self.assertEqual(
            listed, "\n- Lô LOT-2210 có tỷ lệ lỗi bao nhiêu?\n- Máy DG08 bảo dưỡng ngày nào?")

    def test_challenge_without_a_choice_of_turns_only_gets_the_challenge_rule(self):
        question = "sai rồi, xem lại đi"
        only_not_found = (HistoryTurn("Máy DG08 bảo dưỡng ngày nào?", NOT_FOUND),)
        all_answered = (*HISTORY, HistoryTurn("Lô LOT-2222 kiểm bao nhiêu?", "LOT-2222 kiểm 120 [1]."))
        for history in (only_not_found, all_answered):
            with self.subTest(history=history):
                chat = RecordingChat(["Câu hỏi độc lập?"])

                rewrite_question(question, history, chat, is_challenge=True)

                expected = old_rewrite_messages(question, history)
                expected[0]["content"] += f" {CHALLENGE_REWRITE_RULE}"
                self.assertEqual(chat.sent[0], expected)

    def test_default_messages_do_not_list_not_found_questions(self):
        history = (HistoryTurn("Lô LOT-2210 có tỷ lệ lỗi bao nhiêu?", NOT_FOUND),)
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("Hỏi tiếp?", history, chat)

        self.assertEqual(chat.sent[0], old_rewrite_messages("Hỏi tiếp?", history))

    def test_default_messages_are_unchanged_when_every_turn_was_answered(self):
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("Hỏi tiếp?", ANSWERED_HISTORY, chat)

        self.assertEqual(chat.sent[0], old_rewrite_messages("Hỏi tiếp?", ANSWERED_HISTORY))

    def test_question_alone_after_a_not_found_turn_may_ask_for_an_old_question_again(self):
        chat = RecordingChat([f"Câu cũ được hỏi lại: {REWRITTEN}\n{REWRITTEN_LABEL} {REWRITTEN}"])

        rewritten = rewrite_question("cho xin lại câu đầu", CHOICE_HISTORY, chat)

        self.assertEqual(rewritten, REWRITTEN)
        self.assertEqual(chat.sent[0][0]["content"], f"{REWRITE_SYSTEM_PROMPT} {ASKED_AGAIN_RULE}")
        self.assertIn(f"{NOT_FOUND_HEADER}\n- Lô LOT-2210", chat.sent[0][1]["content"])

    def test_question_alone_never_searches_the_working_line(self):
        chat = RecordingChat(["Câu cũ được hỏi lại: Lô LOT-2210 có tỷ lệ lỗi bao nhiêu?"])

        with self.assertRaises(RewriteError):
            rewrite_question("cho xin lại câu đầu", CHOICE_HISTORY, chat)

    def rewritten_choice(self, reply):
        chat = RecordingChat([reply])
        return rewrite_question("trả lời lại coi", CHOICE_HISTORY, chat, is_challenge=True)

    def test_challenge_returns_only_the_question_after_the_label(self):
        final_lines = [
            f"{REWRITTEN_LABEL} {REWRITTEN}",
            f"**{REWRITTEN_LABEL}** {REWRITTEN}",
            f"**Câu hỏi viết lại**: {REWRITTEN}",
            f"\"{REWRITTEN_LABEL}\" {REWRITTEN}",
            f"- {REWRITTEN_LABEL} **{REWRITTEN}**",
            f"4. {REWRITTEN_LABEL} \"{REWRITTEN}\"",
            f"câu hỏi viết lại : {REWRITTEN}",
            f"{REWRITTEN_LABEL}\n\n{REWRITTEN}",
            f"{REWRITTEN_LABEL} {REWRITTEN}\n\nGhi chú: tôi chọn lượt cũ.",
            f"{REWRITTEN_LABEL} {REWRITTEN}\n{REWRITTEN_LABEL}",
            REWRITTEN,
        ]
        for final_line in final_lines:
            with self.subTest(final_line=final_line):
                self.assertEqual(self.rewritten_choice(WORKING_LINES + final_line), REWRITTEN)

    def test_challenge_label_in_decomposed_unicode_is_matched(self):
        reply = unicodedata.normalize("NFD", f"{WORKING_LINES}{REWRITTEN_LABEL} {REWRITTEN}")

        self.assertEqual(self.rewritten_choice(reply), REWRITTEN)

    def test_challenge_question_keeps_its_own_quotes_and_label_text(self):
        questions = [
            'Điều khoản phạt trong "Hợp đồng A-1205"?',
            '"Hợp đồng A-1205" có khác "Hợp đồng B-0803"',
            'Mục "Câu hỏi viết lại: mẫu" ghi gì?',
        ]
        for question in questions:
            with self.subTest(question=question):
                reply = f"{WORKING_LINES}{REWRITTEN_LABEL} {question}"
                self.assertEqual(self.rewritten_choice(reply), question)

    def test_challenge_without_a_final_question_falls_back_to_the_latest_question(self):
        replies = [
            WORKING_LINES,
            WORKING_LINES.splitlines()[0],
            f"{WORKING_LINES}{REWRITTEN_LABEL} ",
            f"{WORKING_LINES}{REWRITTEN_LABEL} không có",
            f"{REWRITTEN_LABEL}\n{WORKING_LINES}",
            f"{WORKING_LINES}Ghi chú: tôi chọn lượt cũ.",
        ]
        for reply in replies:
            with self.subTest(reply=reply):
                self.assertEqual(self.rewritten_choice(reply), CHOICE_HISTORY[-1].question)

    def test_challenge_falling_back_keeps_the_quoted_phrases_of_the_message(self):
        chat = RecordingChat([f"{WORKING_LINES}{REWRITTEN_LABEL} không có"])

        rewritten = rewrite_question("“bao_cao.pdf” ghi khác mà", CHOICE_HISTORY, chat, is_challenge=True)

        self.assertEqual(rewritten, f"{CHOICE_HISTORY[-1].question} “bao_cao.pdf”")

    def test_service_failure_during_a_challenge_with_a_choice_of_turns_still_raises(self):
        with self.assertRaises(RewriteError):
            rewrite_question("sai rồi", CHOICE_HISTORY, RecordingChat([ConnectionError("down")]), is_challenge=True)

    def test_a_rewrite_repeats_an_old_question_whatever_its_case_added_words_or_answer(self):
        for turn in CHOICE_HISTORY:
            for rewritten in (turn.question, turn.question.upper(), f"{turn.question} “bao_cao.pdf”"):
                with self.subTest(rewritten=rewritten):
                    self.assertTrue(repeats_old_question(rewritten, CHOICE_HISTORY))
        self.assertFalse(repeats_old_question("Tuyến Đông có bao nhiêu kiện?", CHOICE_HISTORY))

    def test_a_rewrite_repeats_nothing_when_there_is_no_choice_of_turns(self):
        for turn in ANSWERED_HISTORY:
            with self.subTest(question=turn.question):
                self.assertFalse(repeats_old_question(turn.question, ANSWERED_HISTORY))

    def test_challenge_with_a_new_question_drops_the_old_one(self):
        new_question = "Tuyến Đông có bao nhiêu kiện?"
        final_line = f"{REWRITTEN_LABEL} {REWRITTEN} {new_question}"
        for new_line in (f"Câu hỏi mới: {new_question}", f"**Câu hỏi mới:** {new_question}"):
            with self.subTest(new_line=new_line):
                self.assertEqual(self.rewritten_choice(f"{new_line}\n{final_line}"), new_question)

    def test_challenge_without_a_new_question_on_its_own_line_uses_the_last_line(self):
        for new_line in ("Câu hỏi mới:", "Câu hỏi mới:\nLời đòi xem lại: xem lại", "Câu hỏi mới: Trả lời lại coi."):
            with self.subTest(new_line=new_line):
                self.assertEqual(self.rewritten_choice(f"{new_line}\n{REWRITTEN_LABEL} {REWRITTEN}"), REWRITTEN)

    def test_challenge_one_line_reply_without_a_label_is_kept(self):
        self.assertEqual(self.rewritten_choice("Lịch họp 09:00 của lô LOT-2210"), "Lịch họp 09:00 của lô LOT-2210")

    def test_reply_is_not_parsed_when_the_labelled_lines_were_not_asked_for(self):
        reply = f"{WORKING_LINES}{REWRITTEN_LABEL} {REWRITTEN}"
        for history, is_challenge in ((ANSWERED_HISTORY, False), (HISTORY, False), (HISTORY, True)):
            with self.subTest(is_challenge=is_challenge):
                chat = RecordingChat([reply])

                rewritten = rewrite_question("Hỏi tiếp?", history, chat, is_challenge=is_challenge)

                self.assertEqual(rewritten, reply)

    def test_challenge_does_not_list_an_answer_that_only_contains_the_not_found_sentence(self):
        history = (
            HistoryTurn("Lô LOT-2210 có tỷ lệ lỗi bao nhiêu?", f"Lúc nãy tôi báo: {NOT_FOUND} Thực ra là 2.92% [1]."),
            HistoryTurn("Lô LOT-2222 kiểm bao nhiêu?", "LOT-2222 kiểm 120 [1]."),
        )
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("sai rồi, xem lại đi", history, chat, is_challenge=True)

        self.assertNotIn(NOT_FOUND_HEADER, chat.sent[0][1]["content"])

    def test_challenge_keeps_quoted_phrases(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        chat = RecordingChat(["Điều khoản phạt của hợp đồng thuê A-1205 là gì?"])

        rewritten = rewrite_question(question, HISTORY, chat, is_challenge=True)

        self.assertEqual(
            quoted_source(rewritten, {"data/a.pdf": "Hợp đồng thuê A-1205"}), "data/a.pdf")
        self.assertEqual(chat.sent[0][0]["content"], f"{REWRITE_SYSTEM_PROMPT} {CHALLENGE_REWRITE_RULE}")

    def test_empty_model_reply_raises_rewrite_error(self):
        chat = RecordingChat(["   "])

        with self.assertRaises(RewriteError):
            rewrite_question("Hỏi tiếp?", HISTORY, chat)

    def test_connection_error_becomes_rewrite_error_with_hint(self):
        chat = RecordingChat([ConnectionError("refused")])

        with self.assertRaises(RewriteError) as caught:
            rewrite_question("Hỏi tiếp?", HISTORY, chat)

        self.assertEqual(caught.exception.hint, "ollama serve")

    def test_other_model_error_becomes_rewrite_error(self):
        chat = RecordingChat([RuntimeError("boom")])

        with self.assertRaises(RewriteError):
            rewrite_question("Hỏi tiếp?", HISTORY, chat)

    def test_prompt_asks_to_keep_quoted_phrases_verbatim(self):
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("Hỏi tiếp?", HISTORY, chat)

        self.assertIn("ngoặc kép", chat.sent[0][0]["content"])

    def test_model_dropping_quotes_gets_the_document_name_quoted_back(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        rewritten = rewrite_question(
            question, HISTORY, RecordingChat(["Điều khoản phạt của hợp đồng thuê A-1205 là gì?"]))

        self.assertEqual(
            quoted_source(rewritten, {"data/a.pdf": "Hợp đồng thuê A-1205"}), "data/a.pdf")
        self.assertEqual(len(quoted_phrases(rewritten)), 1)

    def test_model_keeping_the_quoted_phrase_is_not_changed(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        reply = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'

        rewritten = rewrite_question(question, HISTORY, RecordingChat([reply]))

        self.assertEqual(rewritten, reply)
        self.assertEqual(keep_quoted_phrases(question, reply), reply)

    def test_changing_quote_style_still_counts_as_kept(self):
        question = 'Điều khoản phạt trong "Hợp đồng thuê A-1205" là gì?'
        reply = "Điều khoản phạt trong “Hợp đồng thuê A-1205” là gì?"

        rewritten = rewrite_question(question, HISTORY, RecordingChat([reply]))

        self.assertEqual(rewritten, reply)

    def test_without_quoted_phrases_the_rewrite_is_unchanged(self):
        reply = "Điều khoản phạt trong hợp đồng là gì?"

        self.assertEqual(rewrite_question("Còn phạt thì sao?", HISTORY, RecordingChat([reply])), reply)

    def test_prompt_only_uses_the_bounded_recent_history(self):
        turns = tuple(
            HistoryTurn(f"Câu hỏi cũ {number}", f"Trả lời cũ {number} " + "x" * 50) for number in range(7))
        chat = RecordingChat(["Câu hỏi độc lập?"])

        rewrite_question("Hỏi tiếp?", turns, chat)

        user = chat.sent[0][1]["content"]
        self.assertIn("Câu hỏi cũ 6", user)
        self.assertNotIn("Câu hỏi cũ 1", user)
        self.assertNotIn("Câu hỏi cũ 0", user)


if __name__ == "__main__":
    unittest.main()
