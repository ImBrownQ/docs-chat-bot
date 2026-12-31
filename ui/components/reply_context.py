"""Shared parameters for drawing and persisting chart edits under one answer."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReplyContext:
    api: Any = None
    user_id: str = ""
    exchange_id: str = ""
    saved_charts: tuple = ()
    chart_key: str = ""
    suggestions_disabled: bool = False

    @property
    def persist_charts(self):
        return bool(self.api is not None and self.user_id and self.exchange_id)
