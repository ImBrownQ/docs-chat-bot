"""Question-answer log: one JSON line per answer, one per rating, joined by id.

Append-only: a changed rating is a new line, the last one for an id wins."""
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path

from ingestion.settings import CHAT_MODEL

logger = logging.getLogger(__name__)


def now_text():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def citation_fields(number, chunk):
    """The chunk text stays in the store: chunk_id finds it again."""
    return {"n": number, "chunk_id": chunk.chunk_id, "source": chunk.source,
            "pages": list(chunk.pages), "heading_path": list(chunk.heading_path)}


def answer_record(question, channel, answer=None, error=""):
    """channel: "ui" or "cli". Pass the Answer, or the error message the user saw."""
    record = {"type": "answer", "id": uuid.uuid4().hex, "time": now_text(), "channel": channel,
              "model": CHAT_MODEL, "question": question, "answer": "", "not_found": False,
              "cited": False, "error": error, "citations": []}
    if answer is None:
        return record
    record["answer"] = answer.text
    record["not_found"] = answer.not_found
    record["cited"] = answer.cited
    citations = []
    for number, chunk in answer.citations:
        citations.append(citation_fields(number, chunk))
    record["citations"] = citations
    return record


def rating_record(record_id, rating):
    """rating: "up", "down", or None when the user cleared it."""
    return {"type": "rating", "id": record_id, "time": now_text(), "rating": rating}


def append_record(record, path):
    """A failed write is logged and skipped: the answer is still shown."""
    line = json.dumps(record, ensure_ascii=False) + "\n"
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as file:
            file.write(line)
    except OSError:
        logger.exception("Writing the question log to %s failed", path)
