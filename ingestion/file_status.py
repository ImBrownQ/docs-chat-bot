"""The outcome of the last indexing of each file, in a `files` collection next to the chunks.

The UI reads it to warn about files that failed (U11); indexing reads it to skip files whose content and
pipeline have not changed. A separate collection, because a file without chunks has no chunk point to hold it.
It has no vectors: one point per file, its id derived from the source path."""
from dataclasses import asdict, dataclass

from qdrant_client import models

from ingestion.qdrant import qdrant_errors
from ingestion.settings import COLLECTION_PREFIX
from ingestion.store import SCROLL_PAGE, Collection, exists, point_id

FILES = "files"
OK = "ok"
WARNING = "warning"                 # indexed, with parser warnings (blurry page, garbled text)
PARSE_ERROR = "parse_error"         # the store keeps what it had for the file
NO_TEXT = "no_text"                 # same
INDEXED_STATUSES = (OK, WARNING)    # only these are cached: a failure may come from the environment


@dataclass(frozen=True)
class FileStatus:
    source: str
    status: str
    reason: str
    warnings: tuple
    chunk_count: int
    in_store: bool          # the chunks table has rows for the file (from this run or an earlier one)
    content_hash: str       # empty unless indexed
    pipeline_key: str       # empty unless indexed
    indexed_at: str
    kind: str = ""          # a document kind from ingestion.document_kind; empty on rows from before kinds
    kind_chosen: bool = False   # true when the user chose the kind instead of letting it be guessed


def open_files(client, prefix=COLLECTION_PREFIX):
    """No call to the server, as for the chunks: the first save creates the collection."""
    return Collection(client=client, name=prefix + FILES)


def payload_to_status(payload):
    fields = dict(payload)
    fields["warnings"] = tuple(payload["warnings"])
    fields["kind"] = payload.get("kind", "")
    fields["kind_chosen"] = bool(payload.get("kind_chosen", False))
    return FileStatus(**fields)


def save_status(table, status):
    """An upsert is one write: a reader (the UI) never sees the file missing."""
    payload = asdict(status)
    payload["warnings"] = list(status.warnings)
    point = models.PointStruct(id=point_id(status.source), vector={}, payload=payload)
    if not exists(table):
        with qdrant_errors():
            table.client.create_collection(table.name, vectors_config={})
    with qdrant_errors():
        table.client.upsert(table.name, points=[point], wait=True)


def load_statuses(table):
    if not exists(table):
        return []
    statuses = []
    offset = None
    with qdrant_errors():
        while True:
            points, offset = table.client.scroll(table.name, limit=SCROLL_PAGE, offset=offset)
            for point in points:
                statuses.append(payload_to_status(point.payload))
            if offset is None:
                break
    return sorted(statuses, key=status_source)


def status_source(status):
    return status.source


def find_status(table, source):
    if not exists(table):
        return None
    with qdrant_errors():
        points = table.client.retrieve(table.name, ids=[point_id(source)])
    if not points:
        return None
    return payload_to_status(points[0].payload)


def cached_status(table, source, content_hash, pipeline_key):
    """The saved status when this exact content was indexed by this exact pipeline; else None.
    An empty hash (the file could not be read) never matches."""
    if not content_hash:
        return None
    status = find_status(table, source)
    if status is None:
        return None
    if status.status not in INDEXED_STATUSES:
        return None
    if (status.content_hash, status.pipeline_key) != (content_hash, pipeline_key):
        return None
    return status


def files_to_check(table):
    statuses = load_statuses(table)
    return [status for status in statuses if status.status != OK]
