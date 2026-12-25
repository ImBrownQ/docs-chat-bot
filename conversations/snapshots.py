"""Store and load chunk and chart snapshots as rows next to an exchange."""
import json

from conversations.errors import ChartNotFound
from conversations.models import (
    ROLE_RETRIEVED,
    ChartColumn,
    ChartSnapshot,
    ChartTable,
    ChunkSnapshot,
    new_id,
)
from ingestion.models import Chunk


def encode_tuple(values):
    return json.dumps(list(values), ensure_ascii=False)


def decode_tuple(text):
    return tuple(json.loads(text))


def encode_columns(columns):
    payload = [{"name": column.name, "unit": column.unit, "values": list(column.values)} for column in columns]
    return json.dumps(payload, ensure_ascii=False)


def decode_columns(text):
    columns = []
    for item in json.loads(text):
        columns.append(ChartColumn(name=item["name"], unit=item["unit"], values=tuple(item["values"])))
    return tuple(columns)


def insert_chunk_snapshots(connection, exchange_id, snapshots, role=ROLE_RETRIEVED):
    for snapshot in snapshots:
        chunk = snapshot.chunk
        connection.execute(
            """
            INSERT INTO exchange_chunks (
                exchange_id, position, chunk_id, source, title, heading_path, text, pages,
                element_kinds, table_id, table_part, citation_number, citation_order, role
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exchange_id,
                snapshot.position,
                chunk.chunk_id,
                chunk.source,
                chunk.title,
                encode_tuple(chunk.heading_path),
                chunk.text,
                encode_tuple(chunk.pages),
                encode_tuple(chunk.element_kinds),
                chunk.table_id,
                chunk.table_part,
                snapshot.citation_number,
                snapshot.citation_order,
                role,
            ),
        )


def chunk_snapshot_from_row(row):
    chunk = Chunk(
        chunk_id=row["chunk_id"],
        source=row["source"],
        title=row["title"],
        heading_path=decode_tuple(row["heading_path"]),
        text=row["text"],
        pages=decode_tuple(row["pages"]),
        element_kinds=decode_tuple(row["element_kinds"]),
        table_id=row["table_id"],
        table_part=row["table_part"],
    )
    return ChunkSnapshot(
        position=row["position"],
        chunk=chunk,
        citation_number=row["citation_number"],
        citation_order=row["citation_order"],
    )


def load_chunk_snapshots(connection, exchange_id, role=ROLE_RETRIEVED):
    rows = connection.execute(
        "SELECT * FROM exchange_chunks WHERE exchange_id = ? AND role = ? ORDER BY position",
        (exchange_id, role),
    ).fetchall()
    return tuple(chunk_snapshot_from_row(row) for row in rows)


def chart_snapshot_from_row(row):
    table = ChartTable(
        labels=decode_tuple(row["labels"]),
        columns=decode_columns(row["columns"]),
        has_total=bool(row["has_total"]),
    )
    return ChartSnapshot(
        id=row["id"],
        exchange_id=row["exchange_id"],
        position=row["position"],
        source=row["source"],
        table_key=row["table_key"],
        label=row["label"],
        kind=row["kind"],
        selected_columns=decode_tuple(row["selected_columns"]),
        table=table,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def chart_values(chart):
    return (
        chart.exchange_id,
        chart.position,
        chart.source,
        chart.table_key,
        chart.label,
        chart.kind,
        encode_tuple(chart.selected_columns),
        encode_tuple(chart.table.labels),
        int(chart.table.has_total),
        encode_columns(chart.table.columns),
    )


def insert_chart(connection, chart):
    connection.execute(
        """
        INSERT INTO exchange_charts (
            id, exchange_id, position, source, table_key, label, kind,
            selected_columns, labels, has_total, columns, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (chart.id, *chart_values(chart), chart.created_at, chart.updated_at),
    )


def update_chart(connection, chart):
    connection.execute(
        """
        UPDATE exchange_charts
        SET position = ?, source = ?, table_key = ?, label = ?, kind = ?,
            selected_columns = ?, labels = ?, has_total = ?, columns = ?, updated_at = ?
        WHERE id = ? AND exchange_id = ?
        """,
        (*chart_values(chart)[1:], chart.updated_at, chart.id, chart.exchange_id),
    )


def find_chart(connection, exchange_id, chart_id):
    row = connection.execute(
        "SELECT * FROM exchange_charts WHERE exchange_id = ? AND id = ?", (exchange_id, chart_id)).fetchone()
    return chart_snapshot_from_row(row) if row is not None else None


def load_charts(connection, exchange_id):
    rows = connection.execute(
        "SELECT * FROM exchange_charts WHERE exchange_id = ? ORDER BY position", (exchange_id,)).fetchall()
    return tuple(chart_snapshot_from_row(row) for row in rows)


def next_chart_position(connection, exchange_id):
    row = connection.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 FROM exchange_charts WHERE exchange_id = ?", (exchange_id,)).fetchone()
    return row[0]


def chart_snapshot(draft, exchange_id, position, chart_id, created_at, updated_at):
    return ChartSnapshot(
        id=chart_id,
        exchange_id=exchange_id,
        position=position,
        source=draft.source,
        table_key=draft.table_key,
        label=draft.label,
        kind=draft.kind,
        selected_columns=tuple(draft.selected_columns),
        table=draft.table,
        created_at=created_at,
        updated_at=updated_at,
    )


def create_chart(connection, exchange_id, draft, now):
    position = next_chart_position(connection, exchange_id)
    if draft.position is not None:
        position = draft.position
    chart = chart_snapshot(draft, exchange_id, position, new_id(), now, now)
    insert_chart(connection, chart)
    return chart


def replace_chart(connection, exchange_id, draft, now):
    existing = find_chart(connection, exchange_id, draft.id)
    if existing is None:
        raise ChartNotFound(f"Chart not found: {draft.id}")
    position = existing.position if draft.position is None else draft.position
    chart = chart_snapshot(draft, exchange_id, position, existing.id, existing.created_at, now)
    update_chart(connection, chart)
    return chart
