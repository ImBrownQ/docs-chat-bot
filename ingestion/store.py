"""Keep chunks in a Qdrant collection, each with a dense vector (meaning) and a sparse one (BM25 keywords).

The payload has the layout LangChain's QdrantVectorStore reads: {"page_content": text, "metadata": {...}}."""
import uuid
from dataclasses import dataclass
from typing import Any

from qdrant_client import models

from ingestion.models import Chunk
from ingestion.qdrant import qdrant_errors
from ingestion.settings import COLLECTION_PREFIX, EMBED_DIMENSIONS

CHUNKS = "chunks"
DENSE = "dense"
SPARSE = "sparse"
CONTENT_KEY = "page_content"
METADATA_KEY = "metadata"
SOURCE_KEY = "metadata.source"
TITLE_KEY = "metadata.title"
POINT_NAMESPACE = uuid.UUID("6f0c5f5e-4f43-4c8e-9a54-1c7d3b2a9e10")    # fixed: a key always maps to one id
SCROLL_PAGE = 1000


@dataclass(frozen=True)
class Collection:
    client: Any
    name: str
    sparse_embedder: Any = None     # chunks only: turns chunk text into BM25 vectors
    dimensions: int = 0             # chunks only: size of the dense vectors


def point_id(key):
    """Qdrant takes only UUIDs or integers as ids."""
    return str(uuid.uuid5(POINT_NAMESPACE, key))


def source_condition(source):
    return models.FieldCondition(key=SOURCE_KEY, match=models.MatchValue(value=source))


def open_chunks(client, sparse_embedder, prefix=COLLECTION_PREFIX, dimensions=EMBED_DIMENSIONS):
    """No call to the server: the CLIs and the UI open the store before their error handling starts.
    The first write creates the collection; until then, reads see an empty store."""
    return Collection(client=client, name=prefix + CHUNKS, sparse_embedder=sparse_embedder, dimensions=dimensions)


def exists(table):
    with qdrant_errors():
        return table.client.collection_exists(table.name)


def create_chunks(table):
    dense = models.VectorParams(size=table.dimensions, distance=models.Distance.COSINE)
    sparse = models.SparseVectorParams(modifier=models.Modifier.IDF)     # IDF makes it BM25
    with qdrant_errors():
        table.client.create_collection(table.name, vectors_config={DENSE: dense},
                                       sparse_vectors_config={SPARSE: sparse})
        table.client.create_payload_index(table.name, SOURCE_KEY, models.PayloadSchemaType.KEYWORD)


def chunk_metadata(chunk):
    """Plain values only (lists, not tuples): the store saves them as JSON."""
    return {
        "chunk_id": chunk.chunk_id,
        "source": chunk.source,
        "title": chunk.title,
        "heading_path": list(chunk.heading_path),
        "pages": list(chunk.pages),
        "element_kinds": list(chunk.element_kinds),
        "table_id": chunk.table_id,
        "table_part": chunk.table_part,
    }


def chunk_payload(chunk):
    return {CONTENT_KEY: chunk.text, METADATA_KEY: chunk_metadata(chunk)}


def metadata_to_chunk(text, metadata):
    """Search results also carry _id and _collection_name in metadata; only the chunk fields are kept."""
    return Chunk(
        chunk_id=metadata["chunk_id"],
        source=metadata["source"],
        title=metadata["title"],
        heading_path=tuple(metadata["heading_path"]),
        text=text,
        pages=tuple(metadata["pages"]),
        element_kinds=tuple(metadata["element_kinds"]),
        table_id=metadata.get("table_id"),
        table_part=metadata.get("table_part"),
    )


def payload_to_chunk(payload):
    return metadata_to_chunk(payload[CONTENT_KEY], payload[METADATA_KEY])


def has_source(table, source):
    if not exists(table):
        return False
    query_filter = models.Filter(must=[source_condition(source)])
    with qdrant_errors():
        return table.client.count(table.name, count_filter=query_filter, exact=True).count > 0


def check_vectors(table, chunks, vectors):
    """Checked before writing: a bad batch must fail while the old points are still there."""
    if len(chunks) != len(vectors):
        raise ValueError(f"{len(chunks)} chunks but {len(vectors)} vectors")
    for vector in vectors:
        if len(vector) != table.dimensions:
            raise ValueError(f"vector of size {len(vector)}, the store holds {table.dimensions}")


def build_points(table, chunks, vectors):
    texts = [chunk.text for chunk in chunks]
    # Keywords come from the text alone, as the old full-text index did; the dense vector also had the headings.
    sparse_vectors = table.sparse_embedder.embed_documents(texts)
    points = []
    for chunk, vector, sparse in zip(chunks, vectors, sparse_vectors, strict=True):
        keywords = models.SparseVector(indices=sparse.indices, values=sparse.values)
        points.append(models.PointStruct(
            id=point_id(chunk.chunk_id),
            vector={DENSE: vector, SPARSE: keywords},
            payload=chunk_payload(chunk),
        ))
    return points


def replace_source(table, chunks, vectors):
    """Re-indexing a file replaces its points instead of adding duplicates.

    The new points are written first, then the file's other points are removed, so a reader
    (the UI) never sees the file empty, as it would between a delete and an add."""
    check_vectors(table, chunks, vectors)
    if not chunks:
        return
    points = build_points(table, chunks, vectors)
    if not exists(table):
        # ponytail: two writers creating it at the same moment would make one fail; only the UI and the CLI write
        create_chunks(table)
    new_ids = [point.id for point in points]
    sources = sorted({chunk.source for chunk in chunks})
    with qdrant_errors():
        table.client.upsert(table.name, points=points, wait=True)
        for source in sources:
            stale = models.Filter(must=[source_condition(source)], must_not=[models.HasIdCondition(has_id=new_ids)])
            table.client.delete(table.name, points_selector=models.FilterSelector(filter=stale), wait=True)


def count_rows(table):
    if not exists(table):
        return 0
    with qdrant_errors():
        return table.client.count(table.name, exact=True).count


def list_titles(table):
    """{source: title} of every stored file."""
    if not exists(table):
        return {}
    titles = {}
    offset = None
    with qdrant_errors():
        while True:
            # Only the source and title are read, not the text or the vectors.
            points, offset = table.client.scroll(table.name, limit=SCROLL_PAGE, offset=offset,
                                                 with_payload=[SOURCE_KEY, TITLE_KEY], with_vectors=False)
            for point in points:
                metadata = point.payload[METADATA_KEY]
                titles[metadata["source"]] = metadata["title"]
            if offset is None:
                break
    return titles


def chunk_order(chunk):
    """Chunks sort by the number after "#" in their id, not as text ("#2" before "#10")."""
    suffix = chunk.chunk_id.rsplit("#", 1)[-1]
    return (int(suffix) if suffix.isdigit() else 0, chunk.chunk_id)


def list_source_chunks(table, source):
    """Every chunk of one document, in reading order (empty when the store or source has none)."""
    if not exists(table):
        return []
    points = []
    offset = None
    with qdrant_errors():
        while True:
            batch, offset = table.client.scroll(
                table.name, limit=SCROLL_PAGE, offset=offset,
                scroll_filter=models.Filter(must=[source_condition(source)]),
                with_payload=True, with_vectors=False)
            points.extend(batch)
            if offset is None:
                break
    chunks = [payload_to_chunk(point.payload) for point in points]
    return sorted(chunks, key=chunk_order)


def list_sources(table):
    return sorted(list_titles(table))
