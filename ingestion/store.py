"""Keep chunks and their vectors in a LanceDB table, with a full-text index on the text."""
from datetime import timedelta

import lancedb
import pyarrow as pa
from lancedb.index import FTS

from ingestion.models import Chunk
from ingestion.settings import EMBED_DIMENSIONS, TABLE_NAME

TEXT_COLUMN = "text"
ALWAYS_CHECK_LATEST = timedelta(0)
SOURCE_COLUMN = "source"


def chunk_schema(dimensions):
    return pa.schema([
        pa.field("chunk_id", pa.string()),
        pa.field(SOURCE_COLUMN, pa.string()),
        pa.field("title", pa.string()),
        pa.field("heading_path", pa.list_(pa.string())),
        pa.field(TEXT_COLUMN, pa.string()),
        pa.field("pages", pa.list_(pa.int32())),
        pa.field("element_kinds", pa.list_(pa.string())),
        pa.field("vector", pa.list_(pa.float32(), dimensions)),
    ])


def open_table(db_path, dimensions=EMBED_DIMENSIONS):
    """Create the table on first use, open it afterwards.

    Every read checks for a newer table version, so a handle kept open (the UI) sees what
    another handle or process (the indexing CLI) wrote; the default keeps the version it opened.
    """
    return connect(db_path).create_table(TABLE_NAME, schema=chunk_schema(dimensions), exist_ok=True)


def connect(db_path):
    return lancedb.connect(db_path, read_consistency_interval=ALWAYS_CHECK_LATEST)


def has_source(table, source):
    return table.count_rows(f"{SOURCE_COLUMN} = {sql_string(source)}") > 0


def chunk_to_row(chunk, vector):
    return {
        "chunk_id": chunk.chunk_id,
        SOURCE_COLUMN: chunk.source,
        "title": chunk.title,
        "heading_path": list(chunk.heading_path),
        TEXT_COLUMN: chunk.text,
        "pages": list(chunk.pages),
        "element_kinds": list(chunk.element_kinds),
        "vector": vector,
    }


def row_to_chunk(row):
    """Search rows also carry vector, _distance and scores; only the chunk fields are kept."""
    return Chunk(
        chunk_id=row["chunk_id"],
        source=row[SOURCE_COLUMN],
        title=row["title"],
        heading_path=tuple(row["heading_path"]),
        text=row[TEXT_COLUMN],
        pages=tuple(row["pages"]),
        element_kinds=tuple(row["element_kinds"]),
    )


def sql_string(value):
    """Quote a value for a LanceDB filter; a quote inside is doubled, as in SQL."""
    escaped = value.replace("'", "''")
    return f"'{escaped}'"


def replace_source(table, chunks, vectors):
    """Re-indexing a file replaces its rows instead of adding duplicates."""
    if len(chunks) != len(vectors):
        raise ValueError(f"{len(chunks)} chunks but {len(vectors)} vectors")
    if not chunks:
        return
    rows = []
    for chunk, vector in zip(chunks, vectors):
        rows.append(chunk_to_row(chunk, vector))
    # Converting before the delete makes a wrong-length vector fail while the old rows are still there.
    new_rows = pa.Table.from_pylist(rows, schema=table.schema)
    sources = sorted({chunk.source for chunk in chunks})
    for source in sources:
        table.delete(f"{SOURCE_COLUMN} = {sql_string(source)}")
    table.add(new_rows)
    rebuild_text_index(table)


def rebuild_text_index(table):
    """Vietnamese tones change meaning (bán, bàn, ban), so accents are kept; English stemming is off."""
    config = FTS(
        base_tokenizer="simple",
        stem=False,
        remove_stop_words=False,
        ascii_folding=False,
        lower_case=True,
    )
    # The column must be positional: the keyword vector_column_name is rejected for FTS.
    table.create_index(TEXT_COLUMN, config=config, replace=True)


def count_rows(table):
    return table.count_rows()


def list_sources(table):
    # Only the source column is read; to_arrow() would also read every vector.
    source_rows = table.search().select([SOURCE_COLUMN]).limit(None).to_arrow()
    sources = source_rows.column(SOURCE_COLUMN).to_pylist()
    return sorted(set(sources))
