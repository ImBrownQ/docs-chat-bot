import dataclasses
import unittest

from generation.answer import Answer
from generation.history import (
    MAX_HISTORY_CHARS,
    MAX_HISTORY_TURNS,
    HistoryTurn,
    select_history,
    turns_from_exchanges,
)
from tests.store_fakes import make_chunk


@dataclasses.dataclass(frozen=True)
class FakeExchange:
    question: str
    answer: Answer | None = None


def answer(text):
    return Answer(text=text, citations=(), cited=True, not_found=False, chunks=(make_chunk(0, "Nội dung."),))


def small_talk(text):
    return Answer(text=text, citations=(), cited=True, not_found=False, chunks=())


def turn(number):
    return HistoryTurn(question=f"câu {number}", answer=f"đáp {number}")


def history_chars(turns):
    return sum(len(turn.question) + len(turn.answer) for turn in turns)


class SelectHistoryTest(unittest.TestCase):
    def test_keeps_at_most_the_five_most_recent_turns_in_order(self):
        turns = [turn(number) for number in range(8)]

        selected = select_history(turns)

        self.assertEqual(MAX_HISTORY_TURNS, 5)
        self.assertEqual(selected, tuple(turn(number) for number in range(3, 8)))

    def test_empty_history_stays_empty(self):
        self.assertEqual(select_history(()), ())

    def test_character_budget_drops_oldest_turns_first(self):
        turns = [
            HistoryTurn(question="q1", answer="a" * 10),
            HistoryTurn(question="q2", answer="b" * 10),
            HistoryTurn(question="q3", answer="c" * 10),
        ]

        selected = select_history(turns, max_chars=30)

        self.assertEqual([item.question for item in selected], ["q2", "q3"])
        self.assertLessEqual(history_chars(selected), 30)

    def test_default_character_budget_is_enforced(self):
        turns = [HistoryTurn(question=f"câu {number}", answer="x" * (MAX_HISTORY_CHARS // 2))
                 for number in range(5)]

        selected = select_history(turns)

        self.assertTrue(selected)
        self.assertLessEqual(history_chars(selected), MAX_HISTORY_CHARS)
        self.assertEqual(selected[-1], turns[-1])
        self.assertNotIn(turns[0], selected)

    def test_a_single_too_long_turn_is_clipped_to_the_budget(self):
        turns = [HistoryTurn(question="Câu hỏi dài", answer="y" * 200)]

        selected = select_history(turns, max_chars=40)

        self.assertEqual(len(selected), 1)
        self.assertLessEqual(history_chars(selected), 40)
        self.assertTrue(selected[0].question.startswith("Câu hỏi"))
        self.assertTrue(selected[0].answer.endswith("…") or selected[0].answer == "")

    def test_negative_or_zero_limits_give_no_history(self):
        self.assertEqual(select_history([turn(1)], max_turns=0), ())
        self.assertEqual(select_history([turn(1)], max_chars=0), ())

    def test_chars_are_question_plus_answer_length(self):
        self.assertEqual(history_chars([HistoryTurn("abc", "de")]), 5)


class AnswerSmallTalkTest(unittest.TestCase):
    def test_no_chunks_and_not_not_found_is_small_talk(self):
        self.assertTrue(small_talk("Chào bạn!").is_small_talk)

    def test_answer_with_chunks_is_not_small_talk(self):
        self.assertFalse(answer("Trả lời [1].").is_small_talk)

    def test_not_found_without_chunks_is_not_small_talk(self):
        missing = Answer(text="Không tìm thấy.", citations=(), cited=True, not_found=True, chunks=())
        self.assertFalse(missing.is_small_talk)


class TurnsFromExchangesTest(unittest.TestCase):
    def test_only_answer_bearing_exchanges_become_turns(self):
        exchanges = [
            FakeExchange("Câu một", answer("Trả lời một")),
            FakeExchange("Câu lỗi", None),
            FakeExchange("Câu thông báo", None),
            FakeExchange("Câu hai", answer("Trả lời hai [1]")),
        ]

        turns = turns_from_exchanges(exchanges)

        self.assertEqual(turns, (
            HistoryTurn("Câu một", "Trả lời một"),
            HistoryTurn("Câu hai", "Trả lời hai [1]"),
        ))

    def test_small_talk_answers_are_dropped(self):
        exchanges = [
            FakeExchange("hi", small_talk("Chào bạn!")),
            FakeExchange("Câu hai", answer("Trả lời hai [1]")),
            FakeExchange("cảm ơn", small_talk("Không có gì!")),
        ]

        turns = turns_from_exchanges(exchanges)

        self.assertEqual(turns, (HistoryTurn("Câu hai", "Trả lời hai [1]"),))

    def test_not_found_without_chunks_is_kept(self):
        missing = Answer(text="Không tìm thấy.", citations=(), cited=True, not_found=True, chunks=())
        exchanges = [FakeExchange("Câu hỏi", missing)]

        self.assertEqual(turns_from_exchanges(exchanges), (HistoryTurn("Câu hỏi", "Không tìm thấy."),))

    def test_plain_string_answers_are_still_kept(self):
        exchanges = [FakeExchange("Câu hỏi", "Trả lời dạng chuỗi")]

        self.assertEqual(turns_from_exchanges(exchanges), (HistoryTurn("Câu hỏi", "Trả lời dạng chuỗi"),))

    def test_summary_answer_with_chunks_is_kept(self):
        summary = Answer(text="Tóm tắt tài liệu [1].", citations=(), cited=True, not_found=False,
                         chunks=(make_chunk(0, "Nội dung tài liệu."),))
        exchanges = [FakeExchange("Tóm tắt tài liệu “Tiêu đề”", summary)]

        self.assertEqual(turns_from_exchanges(exchanges),
                         (HistoryTurn("Tóm tắt tài liệu “Tiêu đề”", "Tóm tắt tài liệu [1]."),))


if __name__ == "__main__":
    unittest.main()
