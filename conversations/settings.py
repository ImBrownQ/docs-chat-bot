"""Configuration for conversation storage: database path and the demo accounts users pick by hand."""
import json
import os
from dataclasses import dataclass

from conversations.errors import DemoUserConfigError
from ingestion.settings import PROJECT_ROOT

DB_PATH_ENV = "CONVERSATION_DB_PATH"
DEMO_USERS_ENV = "CONVERSATION_DEMO_USERS"
DEFAULT_DB_RELATIVE = ("logs", "conversations.sqlite3")


@dataclass(frozen=True)
class DemoUser:
    user_id: str
    display_name: str


DEFAULT_DEMO_USERS = (
    DemoUser("demo-an", "Nguyễn Văn An"),
    DemoUser("demo-binh", "Trần Thị Bình"),
)


def default_db_path():
    return str(PROJECT_ROOT.joinpath(*DEFAULT_DB_RELATIVE))


def conversation_db_path(raw=None):
    value = os.environ.get(DB_PATH_ENV) if raw is None else raw
    if value is None or not str(value).strip():
        return default_db_path()
    return str(value).strip()


def _demo_user(entry, index):
    if isinstance(entry, DemoUser):
        user_id = entry.user_id
        display_name = entry.display_name
    elif isinstance(entry, dict):
        user_id = entry.get("user_id")
        display_name = entry.get("display_name")
    else:
        raise DemoUserConfigError(f"Demo user #{index + 1} must be a mapping with user_id and display_name.")
    if not isinstance(user_id, str) or not user_id.strip():
        raise DemoUserConfigError(f"Demo user #{index + 1} is missing user_id.")
    if not isinstance(display_name, str) or not display_name.strip():
        raise DemoUserConfigError(f"Demo user #{index + 1} is missing display_name.")
    return DemoUser(user_id.strip(), display_name.strip())


def parse_demo_users(entries):
    if isinstance(entries, str):
        try:
            entries = json.loads(entries)
        except json.JSONDecodeError as error:
            raise DemoUserConfigError("Demo users must be a JSON list of {user_id, display_name} entries.") from error
    if not isinstance(entries, (list, tuple)):
        raise DemoUserConfigError("Demo users must be a list of {user_id, display_name} entries.")
    if not entries:
        raise DemoUserConfigError("At least one demo user is required.")
    users = []
    seen_ids = set()
    for index, entry in enumerate(entries):
        user = _demo_user(entry, index)
        if user.user_id in seen_ids:
            raise DemoUserConfigError(f"Duplicate demo user id: {user.user_id}")
        seen_ids.add(user.user_id)
        users.append(user)
    return tuple(users)


def load_demo_users(raw=None):
    value = os.environ.get(DEMO_USERS_ENV) if raw is None else raw
    if value is None or not str(value).strip():
        return DEFAULT_DEMO_USERS
    return parse_demo_users(value)


CONVERSATION_DB_PATH = conversation_db_path()
DEMO_USERS = load_demo_users()
