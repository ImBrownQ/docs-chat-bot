import json
import tempfile
import unittest
from pathlib import Path

from eval.challenge import CHALLENGE_QUESTIONS
from eval.challenge_cases import load_cases
from generation.history import HistoryTurn
from generation.routing import ACTION_LABELS


def temporary_path(name):
    return Path(tempfile.mkdtemp()) / name


class LoadTest(unittest.TestCase):
    def test_load_reads_history_and_accepts_string_or_list_must_contain(self):
        path = temporary_path("cases.json")
        records = [
            {
                "id": "c1",
                "group": "hoi-nguon",
                "history": [{"question": "Hỏi cũ?", "answer": "Đáp cũ."}],
                "message": "Lấy từ đâu?",
                "source": "a.pdf",
                "must_contain": "Kiểm soát tài liệu",
                "must_not": [],
                "expect": "Nêu mục Kiểm soát tài liệu.",
                "actions": ["ASK"],
            },
            {
                "id": "c2",
                "group": "bot-sai",
                "history": [],
                "message": "Sai rồi?",
                "source": "b.pdf",
                "must_contain": ["hai ngày", "mỗi tuần"],
                "must_not": ["ba ngày"],
                "expect": "Nêu hai ngày.",
                "actions": ["ASK", "REACT"],
            },
        ]
        path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")

        cases = load_cases(path)

        self.assertEqual(cases[0].history, (HistoryTurn("Hỏi cũ?", "Đáp cũ."),))
        self.assertEqual(cases[0].must_contain, ("Kiểm soát tài liệu",))
        self.assertEqual(cases[1].must_contain, ("hai ngày", "mỗi tuần"))
        self.assertEqual(cases[1].actions, frozenset({"ASK", "REACT"}))

    def test_load_rejects_unknown_action_labels(self):
        path = temporary_path("cases.json")
        record = {
            "id": "c1", "group": "bot-sai", "history": [], "message": "x", "source": "a.pdf",
            "must_contain": ["x"], "must_not": [], "expect": "y", "actions": ["ASKK"],
        }
        path.write_text(json.dumps([record], ensure_ascii=False), encoding="utf-8")

        with self.assertRaises(ValueError):
            load_cases(path)


class ShippedQuestionsTest(unittest.TestCase):
    def test_ships_thirty_cases_with_unique_ids_and_valid_labels(self):
        cases = load_cases(CHALLENGE_QUESTIONS)

        self.assertEqual(len(cases), 30)
        self.assertEqual(len({case.id for case in cases}), 30)
        for case in cases:
            self.assertTrue(case.actions, case.id)
            self.assertTrue(case.actions <= ACTION_LABELS, case.id)
            self.assertTrue(case.history, case.id)
            self.assertTrue(case.must_contain, case.id)
            self.assertTrue(case.expect, case.id)
            self.assertTrue(case.message, case.id)
        counts = {}
        for case in cases:
            counts[case.group] = counts.get(case.group, 0) + 1
        self.assertEqual(counts, {
            "bot-sai": 7,
            "user-sai": 5,
            "hoi-nguon": 5,
            "che-kem-cau-moi": 4,
            "nhieu-y": 4,
            "van-lich-su": 5,
        })

    def test_must_contain_is_always_a_list_of_non_empty_strings(self):
        with open(CHALLENGE_QUESTIONS, encoding="utf-8") as file:
            records = json.load(file)
        for record in records:
            must_contain = record["must_contain"]
            self.assertIsInstance(must_contain, list, record["id"])
            self.assertTrue(must_contain, record["id"])
            for phrase in must_contain:
                self.assertIsInstance(phrase, str, record["id"])
                self.assertTrue(phrase.strip(), record["id"])

    def test_four_heldout_hoi_nguon_cases_name_the_document_or_section(self):
        cases = load_cases(CHALLENGE_QUESTIONS)
        named = {
            "hoi-nguon-bao-tri-tu-dien-khu-b": "Thông báo bảo trì tủ điện tổng",
            "hoi-nguon-tong-hoan-ung": "Đề nghị thanh toán công tác phí",
            "hoi-nguon-hieu-luc-quy-trinh-khieu-nai": "Kiểm soát tài liệu",
            "hoi-nguon-doanh-thu-loi-nhuan-q3": "báo cáo tài chính quản trị quý 3 năm 2026",
        }
        for case in cases:
            if case.id in named:
                self.assertEqual(case.must_contain, (named[case.id],), case.id)
        where_five_days = next(case for case in cases if case.id == "where-five-days")
        self.assertEqual(where_five_days.must_contain, ("năm ngày làm việc",))


if __name__ == "__main__":
    unittest.main()
