import tempfile
import unittest
from pathlib import Path

from conversations.errors import (
    ExchangeNotFound,
    InvalidRatingError,
    RatingNotAllowedError,
)
from conversations.models import ExchangeDraft
from conversations.service import ConversationService
from conversations.settings import DemoUser
from conversations.store import ConversationStore
from tests.test_conversation_service import answer_draft

USERS = (DemoUser("user-a", "Người A"), DemoUser("user-b", "Người B"))


def new_service(path):
    return ConversationService(ConversationStore(path), USERS)


class RatingTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "conversations.sqlite3"
        self.service = new_service(self.path)
        self.result = self.service.append_exchange("user-a", None, answer_draft("Hỏi", record_id="rec-1"))

    def test_rating_changes_and_persists_after_reopen(self):
        self.service.rate_exchange("user-a", self.result.exchange.id, "up")
        reopened = new_service(self.path)
        loaded = reopened.load_conversation("user-a", self.result.conversation.id).exchanges[0]
        self.assertEqual(loaded.rating, "up")

        reopened.rate_exchange("user-a", self.result.exchange.id, "down")
        reloaded = new_service(self.path).load_conversation("user-a", self.result.conversation.id).exchanges[0]
        self.assertEqual(reloaded.rating, "down")

        reopened.rate_exchange("user-a", self.result.exchange.id, None)
        cleared = new_service(self.path).load_conversation("user-a", self.result.conversation.id).exchanges[0]
        self.assertIsNone(cleared.rating)

    def test_rating_by_record_id_is_scoped_to_user(self):
        self.service.rate_exchange_by_record("user-a", "rec-1", "up")

        loaded = self.service.load_conversation("user-a", self.result.conversation.id).exchanges[0]
        self.assertEqual(loaded.rating, "up")
        with self.assertRaises(ExchangeNotFound):
            self.service.rate_exchange_by_record("user-b", "rec-1", "down")
        still = self.service.load_conversation("user-a", self.result.conversation.id).exchanges[0]
        self.assertEqual(still.rating, "up")

    def test_rating_other_accounts_exchange_is_not_applied(self):
        with self.assertRaises(ExchangeNotFound):
            self.service.rate_exchange("user-b", self.result.exchange.id, "down")

        loaded = self.service.load_conversation("user-a", self.result.conversation.id).exchanges[0]
        self.assertIsNone(loaded.rating)

    def test_invalid_rating_is_rejected(self):
        with self.assertRaises(InvalidRatingError):
            self.service.rate_exchange("user-a", self.result.exchange.id, "meh")
        with self.assertRaises(InvalidRatingError):
            self.service.rate_exchange_by_record("user-a", "rec-1", "")

    def test_error_and_notice_exchanges_cannot_be_rated(self):
        error_result = self.service.append_exchange(
            "user-a", self.result.conversation.id,
            ExchangeDraft(question="Lỗi", record_id="rec-error", error="Không kết nối được Ollama."))
        notice_result = self.service.append_exchange(
            "user-a", self.result.conversation.id,
            ExchangeDraft(question="Thông báo", record_id="rec-notice", notice="Chưa có nội dung."))

        for exchange_id in (error_result.exchange.id, notice_result.exchange.id):
            with self.assertRaises(RatingNotAllowedError):
                self.service.rate_exchange("user-a", exchange_id, "up")

        loaded = self.service.load_conversation("user-a", self.result.conversation.id).exchanges
        self.assertIsNone(loaded[1].rating)
        self.assertIsNone(loaded[2].rating)

    def test_rating_does_not_change_answer_or_snapshots(self):
        before = self.service.load_conversation("user-a", self.result.conversation.id).exchanges[0]

        self.service.rate_exchange("user-a", self.result.exchange.id, "up")

        after = self.service.load_conversation("user-a", self.result.conversation.id).exchanges[0]
        self.assertEqual(after.answer, before.answer)
        self.assertEqual(after.chunks, before.chunks)
        self.assertGreaterEqual(after.updated_at, before.updated_at)


if __name__ == "__main__":
    unittest.main()
