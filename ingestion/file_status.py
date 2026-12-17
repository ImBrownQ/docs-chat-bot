"""The outcome of the last indexing of each file, in a `files` table next to the chunks.

The UI reads it to warn about files that failed (U11); indexing reads it to skip files whose content and
pipeline have not changed. A separate table, because a file without chunks has no chunk row to hold it."""
from dataclasses import asdict, dataclass

import pyarrow as pa

from ingestion.store import connect, sql_string

FILES_TABLE_NAME = "files"
SOURCE_COLUMN = "source"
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


FILES_SCHEMA = pa.schema([
    pa.field(SOURCE_COLUMN, pa.string()),
    pa.field("status", pa.string()),
    pa.field("reason", pa.string()),
    pa.field("warnings", pa.list_(pa.string())),
    pa.field("chunk_count", pa.int32()),
    pa.field("in_store", pa.bool_()),
    pa.field("content_hash", pa.string()),
    pa.field("pipeline_key", pa.string()),
    pa.field("indexed_at", pa.string()),
])


def open_files_table(db_path):
    return connect(db_path).create_table(FILES_TABLE_NAME, schema=FILES_SCHEMA, exist_ok=True)


def row_to_status(row):
    fields = dict(row)
    fields["warnings"] = tuple(row["warnings"])
    return FileStatus(**fields)


def save_status(table, status):
    row = asdict(status)
    row["warnings"] = list(status.warnings)
    new_rows = pa.Table.from_pylist([row], schema=FILES_SCHEMA)
    # one commit: a reader (the UI) never sees the file missing, as it would between a delete and an add
    upsert = table.merge_insert(SOURCE_COLUMN).when_matched_update_all().when_not_matched_insert_all()
    upsert.execute(new_rows)


def load_statuses(table):
    rows = table.to_arrow().to_pylist()
    statuses = [row_to_status(row) for row in rows]
    return sorted(statuses, key=status_source)


def status_source(status):
    return status.source


def find_status(table, source):
    rows = table.search().where(f"{SOURCE_COLUMN} = {sql_string(source)}").limit(1).to_list()
    if not rows:
        return None
    return row_to_status(rows[0])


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
