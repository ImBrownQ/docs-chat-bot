import os
import unittest
from pathlib import Path
from unittest.mock import patch

from conversations.errors import DemoUserConfigError
from conversations.settings import (
    DEFAULT_DEMO_USERS,
    PROJECT_ROOT,
    DemoUser,
    conversation_db_path,
    load_demo_users,
    parse_demo_users,
)


class DatabasePathTest(unittest.TestCase):
    def test_default_path_is_under_the_project_logs_folder(self):
        with patch.dict(os.environ, {}, clear=True):
            path = Path(conversation_db_path())

        self.assertTrue(path.is_relative_to(PROJECT_ROOT))
        self.assertEqual(path.parent.name, "logs")
        self.assertEqual(path.name, "conversations.sqlite3")

    def test_environment_overrides_the_path(self):
        with patch.dict(os.environ, {"CONVERSATION_DB_PATH": "/tmp/custom.sqlite3"}):
            self.assertEqual(conversation_db_path(), "/tmp/custom.sqlite3")

    def test_blank_value_falls_back_to_the_default(self):
        self.assertEqual(conversation_db_path("   "), str(PROJECT_ROOT / "logs" / "conversations.sqlite3"))


class DemoUsersTest(unittest.TestCase):
    def test_default_users_have_stable_ids_and_names(self):
        ids = [user.user_id for user in DEFAULT_DEMO_USERS]

        self.assertGreaterEqual(len(ids), 2)
        self.assertEqual(len(ids), len(set(ids)))
        for user in DEFAULT_DEMO_USERS:
            self.assertTrue(user.user_id.strip())
            self.assertTrue(user.display_name.strip())

    def test_json_list_is_parsed(self):
        users = parse_demo_users('[{"user_id": "a", "display_name": "Nguyễn A"}]')

        self.assertEqual(users, (DemoUser("a", "Nguyễn A"),))

    def test_demo_user_entries_are_accepted(self):
        users = parse_demo_users([DemoUser("a", "A"), {"user_id": "b", "display_name": "B"}])

        self.assertEqual([user.user_id for user in users], ["a", "b"])

    def test_duplicate_id_is_an_error_that_names_the_id(self):
        with self.assertRaises(DemoUserConfigError) as caught:
            parse_demo_users([{"user_id": "a", "display_name": "A"}, {"user_id": "a", "display_name": "B"}])

        self.assertIn("a", str(caught.exception))

    def test_missing_id_is_an_error(self):
        with self.assertRaises(DemoUserConfigError) as caught:
            parse_demo_users([{"display_name": "A"}])

        self.assertIn("user_id", str(caught.exception))

    def test_blank_id_is_an_error(self):
        with self.assertRaises(DemoUserConfigError):
            parse_demo_users([{"user_id": "  ", "display_name": "A"}])

    def test_missing_display_name_is_an_error(self):
        with self.assertRaises(DemoUserConfigError) as caught:
            parse_demo_users([{"user_id": "a"}])

        self.assertIn("display_name", str(caught.exception))

    def test_empty_list_is_an_error(self):
        with self.assertRaises(DemoUserConfigError):
            parse_demo_users([])

    def test_invalid_json_is_an_error(self):
        with self.assertRaises(DemoUserConfigError):
            parse_demo_users("not json")

    def test_load_reads_the_environment(self):
        raw = '[{"user_id": "x", "display_name": "X"}]'
        with patch.dict(os.environ, {"CONVERSATION_DEMO_USERS": raw}):
            users = load_demo_users()

        self.assertEqual(users, (DemoUser("x", "X"),))

    def test_load_without_environment_returns_defaults(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(load_demo_users(), DEFAULT_DEMO_USERS)


if __name__ == "__main__":
    unittest.main()
